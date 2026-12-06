"""Configuration loader, schema validation, and cache management."""

import functools
import threading
import weakref
from datetime import timedelta
from pathlib import Path
from typing import Any

import attrs
import cattrs
import yaml

from prostor.enums import (
    ProxyPoolType,
    ProxyProviderName,
    ProxyServerProtocol,
)
from prostor.exceptions import (
    ConfigurationError,
    UnsupportedPoolError,
)
from prostor.models import (
    AuthFormatConfig,
    AuthTarget,
    ParamRuleConfig,
    ParamStyle,
    PoolConfig,
    ProviderConfig,
    ResolvedPoolConfig,
    RotationConfig,
    StickyConfig,
    StickyStrategy,
)
from prostor.types import ConfigPathInput
from prostor.validators import validate_lifetime

_CONFIG_LOCK = threading.Lock()
_CONFIG_CACHE: dict[ProxyProviderName | Path, ProviderConfig] = {}
_POOL_CACHE: dict[
    tuple[int, ProxyPoolType],
    tuple[weakref.ref[ProviderConfig], ResolvedPoolConfig],
] = {}
_VALID_CONTEXT_TOKENS = frozenset(
    {"sticky", "ip_lock"} | {f"protocol:{p.value}" for p in ProxyServerProtocol}
)
_DFS_VISITING = 1
_DFS_VISITED = 2


def _get_assets_dir() -> Path:
    """Return the path to the bundled provider assets directory.

    Returns:
        Path to assets/providers directory.
    """
    return Path(__file__).parent / "assets" / "providers"


def _normalize_lowercase_tuple(raw_val: Any) -> tuple[str, ...] | None:
    """Normalize a raw YAML string or sequence field into a lowercase tuple or None."""
    if raw_val is None:
        return None
    if isinstance(raw_val, (list, tuple)):
        return tuple(str(x).strip().lower() for x in raw_val)
    return (str(raw_val).strip().lower(),)


def _normalize_converters_field(data: dict[str, Any]) -> None:
    """Normalize 'converters' in raw ParamRuleConfig dict."""
    if "converters" in data:
        val = data["converters"]
        if val is not None:
            data["converters"] = (
                tuple(val) if isinstance(val, (list, tuple)) else (str(val),)
            )


def _structure_param_rule(
    converter: cattrs.Converter, data: Any, type_: type[ParamRuleConfig]
) -> ParamRuleConfig:
    """Structure ParamRuleConfig normalizing converters and constraints.

    Args:
        converter: Active cattrs converter.
        data: Raw dictionary or ParamRuleConfig data.
        type_: Target ParamRuleConfig class.

    Returns:
        Structured ParamRuleConfig instance.
    """
    if isinstance(data, dict):
        data = dict(data)
        _normalize_converters_field(data)
        if "min_lifetime" in data and data["min_lifetime"] is not None:
            data["min_lifetime"] = validate_lifetime(data["min_lifetime"])
        if "max_lifetime" in data and data["max_lifetime"] is not None:
            data["max_lifetime"] = validate_lifetime(data["max_lifetime"])
        for list_field in (
            "allowed_countries",
            "allowed_values",
            "requires",
            "incompatible_with",
        ):
            if list_field in data:
                data[list_field] = _normalize_lowercase_tuple(data[list_field])
    return converter.structure_attrs_fromdict(data, type_)


def _structure_auth_format_config(
    converter: cattrs.Converter, data: Any, type_: type[AuthFormatConfig]
) -> AuthFormatConfig:
    """Structure AuthFormatConfig and check for collisions between main_params and extra_params.

    Args:
        converter: Active cattrs converter.
        data: Raw dictionary or AuthFormatConfig data.
        type_: Target AuthFormatConfig class.

    Returns:
        Structured AuthFormatConfig instance.

    Raises:
        ConfigurationError: If collisions exist between main_params and extra_params.
    """
    cfg = converter.structure_attrs_fromdict(data, type_)
    collisions = set(cfg.main_params) & set(cfg.extra_params)
    if collisions:
        collision_str = ", ".join(sorted(collisions))
        raise ConfigurationError(
            f"Parameter name collision between main_params and extra_params: {collision_str}."
        )
    return cfg


def _structure_provider_name(value: Any, _: Any) -> ProxyProviderName | str:
    """Structure provider name as ProxyProviderName for built-ins or normalized str for custom."""
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError("Provider 'name' must be a non-empty string.")
    clean_name = value.strip().lower()
    try:
        return ProxyProviderName(clean_name)
    except ValueError:
        return clean_name


def _structure_sticky_config(
    converter: cattrs.Converter, data: Any, type_: type[StickyConfig]
) -> StickyConfig:
    """Structure StickyConfig and record which fields were explicitly set in YAML."""
    if isinstance(data, dict):
        explicit = frozenset(str(k) for k in data if k != "explicit_fields")
        cfg = converter.structure_attrs_fromdict(data, type_)
        return attrs.evolve(cfg, explicit_fields=explicit)
    return converter.structure_attrs_fromdict(data, type_)


def _build_converter() -> cattrs.Converter:
    """Configure cattrs Converter for structuring provider specifications.

    Returns:
        Configured cattrs Converter instance.
    """
    converter = cattrs.Converter()

    # Enum hooks
    converter.register_structure_hook(ProxyProviderName | str, _structure_provider_name)
    converter.register_structure_hook(ProxyPoolType, lambda v, _: ProxyPoolType(v))
    converter.register_structure_hook(
        ProxyServerProtocol, lambda v, _: ProxyServerProtocol(v)
    )
    converter.register_structure_hook(ParamStyle, lambda v, _: ParamStyle(v))
    converter.register_structure_hook(AuthTarget, lambda v, _: AuthTarget(v))
    converter.register_structure_hook(StickyStrategy, lambda v, _: StickyStrategy(v))
    converter.register_structure_hook(
        timedelta, lambda v, _: v if isinstance(v, timedelta) else validate_lifetime(v)
    )

    converter.register_structure_hook(
        ParamRuleConfig, lambda d, t: _structure_param_rule(converter, d, t)
    )
    converter.register_structure_hook(
        AuthFormatConfig, lambda d, t: _structure_auth_format_config(converter, d, t)
    )
    converter.register_structure_hook(
        StickyConfig, lambda d, t: _structure_sticky_config(converter, d, t)
    )

    return converter


_CONVERTER = _build_converter()


def _read_and_parse_yaml(target_file: Path, context_label: str) -> ProviderConfig:
    """Read and structure a provider YAML specification file into ProviderConfig."""
    try:
        raw_text = target_file.read_text(encoding="utf-8")
    except FileNotFoundError as err:
        raise ConfigurationError(
            f"Specification file not found for {context_label}: {target_file}"
        ) from err
    except OSError as err:
        raise ConfigurationError(
            f"Failed to read specification file: {target_file}: {err}"
        ) from err

    try:
        parsed_yaml = yaml.safe_load(raw_text)
        if not isinstance(parsed_yaml, dict):
            raise ConfigurationError(
                f"Invalid YAML structure in {target_file}: expected dictionary root"
            )
        return _CONVERTER.structure(parsed_yaml, ProviderConfig)
    except ConfigurationError:
        raise
    except Exception as err:
        raise ConfigurationError(
            f"Failed to parse or validate provider config for {context_label}: {err}"
        ) from err


def load_provider_config(provider_name: ProxyProviderName) -> ProviderConfig:
    """Load, validate, and cache a built-in provider specification from bundled YAML.

    Args:
        provider_name: Target built-in proxy provider name.

    Returns:
        Validated ProviderConfig instance.

    Raises:
        ConfigurationError: If the YAML file is not found or fails validation.
    """
    with _CONFIG_LOCK:
        if provider_name in _CONFIG_CACHE:
            return _CONFIG_CACHE[provider_name]

        target_file = _get_assets_dir() / f"{provider_name.value}.yaml"
        config = _read_and_parse_yaml(target_file, f"provider '{provider_name.value}'")
        _CONFIG_CACHE[provider_name] = config
        return config


def load_custom_provider_config(
    config_path: ConfigPathInput,
    *,
    reload: bool = False,
) -> ProviderConfig:
    """Load, validate, and cache a custom provider specification from a YAML file.

    Args:
        config_path: Path to custom provider YAML specification file.
        reload: If True, bypass the in-memory cache and re-read the YAML file.

    Returns:
        Validated ProviderConfig instance with non-built-in string name.

    Raises:
        ConfigurationError: If the YAML file is missing, invalid, or uses a built-in provider name.
    """
    resolved_path = Path(config_path).resolve()

    with _CONFIG_LOCK:
        if not reload and resolved_path in _CONFIG_CACHE:
            return _CONFIG_CACHE[resolved_path]

        config = _read_and_parse_yaml(resolved_path, f"custom config '{resolved_path}'")
        if isinstance(config.name, ProxyProviderName):
            raise ConfigurationError(
                f"Custom configuration cannot use built-in provider name '{config.name.value}'."
            )

        _CONFIG_CACHE[resolved_path] = config
        return config


def _merge_param_rule(
    base: ParamRuleConfig, override: ParamRuleConfig
) -> ParamRuleConfig:
    """Merge base parameter rule with pool-level override rule.

    Args:
        base: Ancestor parameter rule configuration.
        override: Pool-level parameter rule override.

    Returns:
        Merged ParamRuleConfig instance.
    """
    return ParamRuleConfig(
        style=override.style if override.style is not None else base.style,
        key=override.key if override.key is not None else base.key,
        kv_separator=(
            override.kv_separator
            if override.kv_separator is not None
            else base.kv_separator
        ),
        converters=(
            override.converters if override.converters is not None else base.converters
        ),
        default=override.default if override.default is not None else base.default,
        allowed_countries=(
            override.allowed_countries
            if override.allowed_countries is not None
            else base.allowed_countries
        ),
        allowed_values=(
            override.allowed_values
            if override.allowed_values is not None
            else base.allowed_values
        ),
        min_lifetime=(
            override.min_lifetime
            if override.min_lifetime is not None
            else base.min_lifetime
        ),
        max_lifetime=(
            override.max_lifetime
            if override.max_lifetime is not None
            else base.max_lifetime
        ),
        requires=override.requires if override.requires is not None else base.requires,
        incompatible_with=(
            override.incompatible_with
            if override.incompatible_with is not None
            else base.incompatible_with
        ),
    )


def _merge_param_rules(
    base: dict[str, ParamRuleConfig],
    override: dict[str, ParamRuleConfig],
) -> dict[str, ParamRuleConfig]:
    """Merge base and override parameter rule dictionaries.

    Args:
        base: Dictionary of ancestor parameter rules.
        override: Dictionary of overriding parameter rules.

    Returns:
        Dictionary containing merged parameter rules.
    """
    result = dict(base)
    for k, v in override.items():
        if k in result:
            result[k] = _merge_param_rule(result[k], v)
        else:
            result[k] = v
    return result


def _merge_auth_format(
    base: AuthFormatConfig | None, override: AuthFormatConfig | None
) -> AuthFormatConfig | None:
    """Merge base and override authentication format configurations.

    Args:
        base: Ancestor authentication format configuration.
        override: Child authentication format configuration.

    Returns:
        Merged AuthFormatConfig or None if both are None.
    """
    if base is None:
        return override
    if override is None:
        return base

    merged_target = override.target if override.target is not None else base.target
    merged_separator = (
        override.separator if override.separator is not None else base.separator
    )
    merged_base_separator = (
        override.base_separator
        if override.base_separator is not None
        else base.base_separator
    )
    merged_default_style = (
        override.default_style
        if override.default_style is not None
        else base.default_style
    )
    merged_kv_separator = (
        override.kv_separator
        if override.kv_separator is not None
        else base.kv_separator
    )
    merged_param_order = (
        override.param_order if override.param_order else base.param_order
    )
    merged_main_params = _merge_param_rules(base.main_params, override.main_params)
    merged_extra_params = _merge_param_rules(base.extra_params, override.extra_params)

    return AuthFormatConfig(
        target=merged_target,
        separator=merged_separator,
        base_separator=merged_base_separator,
        default_style=merged_default_style,
        kv_separator=merged_kv_separator,
        param_order=merged_param_order,
        main_params=merged_main_params,
        extra_params=merged_extra_params,
    )


def _finalize_param_rules(
    rules: dict[str, ParamRuleConfig],
    default_style: ParamStyle,
) -> dict[str, ParamRuleConfig]:
    """Normalize optional style, list, and relation fields on parameter rules."""
    return {
        name: attrs.evolve(
            rule,
            style=default_style if rule.style is None else rule.style,
            converters=() if rule.converters is None else rule.converters,
            allowed_countries=(
                () if rule.allowed_countries is None else rule.allowed_countries
            ),
            allowed_values=(() if rule.allowed_values is None else rule.allowed_values),
            requires=() if rule.requires is None else rule.requires,
            incompatible_with=(
                () if rule.incompatible_with is None else rule.incompatible_with
            ),
        )
        for name, rule in rules.items()
    }


def _finalize_auth_format(
    fmt: AuthFormatConfig | None, provider_name: str, pool_type: str
) -> AuthFormatConfig:
    """Ensure all required AuthFormatConfig attributes have concrete defaults.

    Args:
        fmt: Candidate merged AuthFormatConfig.
        provider_name: Provider name for error messages.
        pool_type: Pool name for error messages.

    Returns:
        Finalized AuthFormatConfig with no None fields on required attributes.

    Raises:
        ConfigurationError: If fmt is None.
    """
    if fmt is None:
        raise ConfigurationError(
            f"Auth format is not specified for provider '{provider_name}', pool '{pool_type}'."
        )

    collisions = set(fmt.main_params) & set(fmt.extra_params)
    if collisions:
        collision_str = ", ".join(sorted(collisions))
        raise ConfigurationError(
            f"Parameter name collision between main_params and extra_params "
            f"for provider '{provider_name}', pool '{pool_type}': {collision_str}."
        )

    resolved_default_style = (
        fmt.default_style if fmt.default_style is not None else ParamStyle.KV
    )

    return AuthFormatConfig(
        target=fmt.target if fmt.target is not None else AuthTarget.USERNAME,
        separator=fmt.separator if fmt.separator is not None else "-",
        base_separator=fmt.base_separator,
        default_style=resolved_default_style,
        kv_separator=fmt.kv_separator if fmt.kv_separator is not None else "-",
        param_order=fmt.param_order,
        main_params=_finalize_param_rules(fmt.main_params, resolved_default_style),
        extra_params=_finalize_param_rules(fmt.extra_params, resolved_default_style),
    )


def _validate_single_param_relations(
    param_name: str,
    all_params: dict[str, ParamRuleConfig],
    valid_targets: set[str],
    context_label: str,
) -> None:
    """Validate targets, self-references, and contradictions for one parameter rule."""
    rule = all_params[param_name]
    reqs = rule.requires or ()
    incomps = rule.incompatible_with or ()

    for label, targets in (("requires", reqs), ("incompatible_with", incomps)):
        for target in targets:
            if not target or target not in valid_targets:
                raise ConfigurationError(
                    f"Parameter '{param_name}' in {context_label} "
                    f"references unknown {label} target '{target}'."
                )
            if target == param_name:
                raise ConfigurationError(
                    f"Parameter '{param_name}' in {context_label} "
                    f"cannot reference itself in '{label}'."
                )

    overlap = set(reqs) & set(incomps)
    if overlap:
        overlap_str = ", ".join(sorted(overlap))
        raise ConfigurationError(
            f"Parameter '{param_name}' in {context_label} "
            f"has contradictory requires and incompatible_with for: {overlap_str}."
        )

    for req in reqs:
        target_rule = all_params.get(req)
        if target_rule and param_name in (target_rule.incompatible_with or ()):
            raise ConfigurationError(
                f"Contradictory rules in {context_label}: "
                f"'{param_name}' requires '{req}', which lists '{param_name}' in incompatible_with."
            )


def _detect_requires_cycles(
    all_params: dict[str, ParamRuleConfig],
    provider_name: str,
    pool_type: str,
) -> None:
    """Detect circular requires dependencies across all declared parameters."""
    state: dict[str, int] = {}

    def _visit(node: str) -> None:
        node_state = state.get(node, 0)
        if node_state == _DFS_VISITING:
            raise ConfigurationError(
                f"Circular 'requires' dependency detected involving '{node}' "
                f"in provider '{provider_name}', pool '{pool_type}'."
            )
        if node_state == _DFS_VISITED:
            return
        state[node] = _DFS_VISITING
        for dep in all_params[node].requires or ():
            if dep in all_params:
                _visit(dep)
        state[node] = _DFS_VISITED

    for param_name in all_params:
        if state.get(param_name, 0) == 0:
            _visit(param_name)


def _validate_param_relations_config(
    all_params: dict[str, ParamRuleConfig],
    provider_name: str,
    pool_type: str,
) -> None:
    """Validate requires and incompatible_with references, contradictions, and cycles."""
    valid_targets = set(all_params) | _VALID_CONTEXT_TOKENS
    context_label = f"provider '{provider_name}', pool '{pool_type}'"
    for param_name in all_params:
        _validate_single_param_relations(
            param_name, all_params, valid_targets, context_label
        )
    _detect_requires_cycles(all_params, provider_name, pool_type)


_STICKY_MERGE_FIELDS = (
    "strategy",
    "param_name",
    "id_length",
    "min_port",
    "max_port",
    "min_session_id",
    "max_session_id",
    "ip_lock",
)


def _merge_sticky(base: StickyConfig, override: StickyConfig) -> StickyConfig:
    """Merge base and override StickyConfig field-by-field when sharing the same strategy."""
    if override.explicit_fields:
        if (
            "strategy" in override.explicit_fields
            and override.strategy != base.strategy
        ):
            return override
        merged_kwargs = {
            field: getattr(override, field)
            if field in override.explicit_fields
            else getattr(base, field)
            for field in _STICKY_MERGE_FIELDS
        }
        return StickyConfig(
            **merged_kwargs,
            explicit_fields=base.explicit_fields | override.explicit_fields,
        )

    if override.strategy != base.strategy:
        return override

    return StickyConfig(
        strategy=override.strategy,
        param_name=override.param_name,
        id_length=override.id_length,
        min_port=override.min_port if override.min_port is not None else base.min_port,
        max_port=override.max_port if override.max_port is not None else base.max_port,
        min_session_id=(
            override.min_session_id
            if override.min_session_id is not None
            else base.min_session_id
        ),
        max_session_id=(
            override.max_session_id
            if override.max_session_id is not None
            else base.max_session_id
        ),
        ip_lock=override.ip_lock if override.ip_lock is not None else base.ip_lock,
    )


def _merge_rotation(
    base: RotationConfig | None, override: RotationConfig | None
) -> RotationConfig | None:
    """Merge base and override rotation configurations.

    Args:
        base: Ancestor rotation configuration.
        override: Child rotation configuration.

    Returns:
        Merged RotationConfig or None if both are None.
    """
    if base is None:
        return override
    if override is None:
        return base

    merged_rotation_flag = (
        override.rotation_flag
        if override.rotation_flag is not None
        else base.rotation_flag
    )
    if base.sticky is None:
        merged_sticky = override.sticky
    elif override.sticky is None:
        merged_sticky = base.sticky
    else:
        merged_sticky = _merge_sticky(base.sticky, override.sticky)

    return RotationConfig(
        rotation_flag=merged_rotation_flag,
        sticky=merged_sticky,
    )


def _merge_pool_configs(base: PoolConfig, override: PoolConfig) -> PoolConfig:
    """Merge two PoolConfig instances hierarchically.

    Args:
        base: Base configuration (e.g. common or ancestor pool).
        override: Child configuration overriding base fields.

    Returns:
        Merged PoolConfig.
    """
    merged_hosts = {**base.hosts, **override.hosts}
    merged_ports = {**base.ports, **override.ports}
    merged_auth_format = _merge_auth_format(base.auth_format, override.auth_format)
    merged_rotation = _merge_rotation(base.rotation, override.rotation)
    merged_supported_main_params = (
        override.supported_main_params
        if override.supported_main_params is not None
        else base.supported_main_params
    )
    merged_supported_extra_params = (
        override.supported_extra_params
        if override.supported_extra_params is not None
        else base.supported_extra_params
    )

    return PoolConfig(
        extends=override.extends,
        hosts=merged_hosts,
        ports=merged_ports,
        auth_format=merged_auth_format,
        rotation=merged_rotation,
        supported_main_params=merged_supported_main_params,
        supported_extra_params=merged_supported_extra_params,
    )


def _resolve_pool_chain(
    provider_config: ProviderConfig, pool_type: ProxyPoolType
) -> list[PoolConfig]:
    """Build the inheritance chain of PoolConfig instances from root to target pool.

    Args:
        provider_config: Provider configuration containing pools.
        pool_type: Target pool type to resolve.

    Returns:
        List of PoolConfig objects ordered [common, ancestor..., target_pool].

    Raises:
        UnsupportedPoolError: If pool_type is not configured in provider_config.pools.
        ConfigurationError: If circular inheritance is detected or an unknown pool is extended.
    """
    if pool_type not in provider_config.pools:
        raise UnsupportedPoolError(
            f"Pool '{pool_type.value}' is not supported by provider '{provider_config.name!s}'."
        )

    chain_types: list[ProxyPoolType] = []
    visited: set[ProxyPoolType] = set()
    curr: ProxyPoolType | None = pool_type

    while curr is not None:
        if curr in visited:
            raise ConfigurationError(
                f"Circular extends reference detected in provider '{provider_config.name!s}': "
                f"'{curr.value}' is already in the inheritance chain."
            )
        if curr not in provider_config.pools:
            raise ConfigurationError(
                f"Pool '{curr.value}' referenced in extends is not supported by provider "
                f"'{provider_config.name!s}'."
            )
        visited.add(curr)
        chain_types.append(curr)
        curr = provider_config.pools[curr].extends

    chain_types.reverse()
    return [provider_config.common] + [provider_config.pools[t] for t in chain_types]


_MIN_VALID_PORT = 1
_MAX_VALID_PORT = 65535


def _validate_int_bounds(
    min_val: int | None,
    max_val: int | None,
    bounds: tuple[int, int | None],
    labels: tuple[str, str, str],
    context_label: str,
) -> None:
    """Validate optional min/max integer bounds."""
    min_allowed, max_allowed = bounds
    min_field, max_field, range_label = labels
    for field_name, val in ((min_field, min_val), (max_field, max_val)):
        if val is not None and (
            val < min_allowed or (max_allowed is not None and val > max_allowed)
        ):
            raise ConfigurationError(f"Invalid {field_name}={val} in {context_label}.")
    if min_val is not None and max_val is not None and min_val > max_val:
        raise ConfigurationError(
            f"Invalid {range_label} [{min_val}, {max_val}] in {context_label}."
        )


def _validate_sticky_invariants(
    sticky: StickyConfig | None, context_label: str
) -> None:
    """Validate sticky session configuration bounds and lengths."""
    if sticky is None:
        return
    if sticky.strategy == StickyStrategy.SESSION_ID and sticky.id_length < 1:
        raise ConfigurationError(
            f"Sticky 'id_length' must be >= 1 in {context_label}, got {sticky.id_length}."
        )
    _validate_int_bounds(
        sticky.min_port,
        sticky.max_port,
        (_MIN_VALID_PORT, _MAX_VALID_PORT),
        ("min_port", "max_port", "port range"),
        context_label,
    )
    _validate_int_bounds(
        sticky.min_session_id,
        sticky.max_session_id,
        (1, None),
        ("min_session_id", "max_session_id", "numeric session ID range"),
        context_label,
    )


def _validate_resolved_pool_invariants(
    auth_format: AuthFormatConfig,
    rotation: RotationConfig,
    provider_name: str,
    pool_type: str,
) -> None:
    """Validate structural invariants on resolved auth_format and rotation config."""
    context_label = f"provider '{provider_name}', pool '{pool_type}'"

    seen_order: set[str] = set()
    duplicates: list[str] = []
    for token in auth_format.param_order:
        if token in seen_order and token not in duplicates:
            duplicates.append(token)
        seen_order.add(token)
    if duplicates:
        dup_str = ", ".join(duplicates)
        raise ConfigurationError(
            f"Duplicate token(s) in param_order for {context_label}: {dup_str}."
        )

    for param_name, rule in auth_format.all_params.items():
        if (
            rule.min_lifetime is not None
            and rule.max_lifetime is not None
            and rule.min_lifetime > rule.max_lifetime
        ):
            raise ConfigurationError(
                f"Invalid lifetime range for parameter '{param_name}' in {context_label}: "
                "min_lifetime cannot exceed max_lifetime."
            )

    _validate_sticky_invariants(rotation.sticky, context_label)


def _make_pool_cache_ref(
    provider_config: ProviderConfig,
    pool_cache_key: tuple[int, ProxyPoolType],
) -> weakref.ref[ProviderConfig]:
    """Create a weakref that removes the cache entry when provider_config is collected."""

    def _cleanup(ref: weakref.ref[ProviderConfig]) -> None:
        with _CONFIG_LOCK:
            entry = _POOL_CACHE.get(pool_cache_key)
            if entry is not None and entry[0] is ref:
                del _POOL_CACHE[pool_cache_key]

    return weakref.ref(provider_config, _cleanup)


def resolve_pool_config(
    provider_config: ProviderConfig, pool_type: ProxyPoolType
) -> ResolvedPoolConfig:
    """Merge common, extended ancestors, and pool-specific configurations into a ResolvedPoolConfig.

    Args:
        provider_config: Provider specification instance.
        pool_type: Target pool type to resolve.

    Returns:
        ResolvedPoolConfig with effective values.

    Raises:
        UnsupportedPoolError: If pool_type is not configured in the provider.
        ConfigurationError: If required fields (e.g. hosts or auth_format) are missing,
            or if circular/invalid extends are detected.
    """
    pool_cache_key = (id(provider_config), pool_type)
    with _CONFIG_LOCK:
        entry = _POOL_CACHE.get(pool_cache_key)
        if entry is not None and entry[0]() is provider_config:
            return entry[1]

        chain = _resolve_pool_chain(provider_config, pool_type)
        merged_pool = functools.reduce(_merge_pool_configs, chain)

        # Resolve hosts
        if not merged_pool.hosts:
            raise ConfigurationError(
                f"Host is not specified for provider '{provider_config.name!s}', pool '{pool_type.value}'."
            )

        # Resolve auth format
        auth_format = _finalize_auth_format(
            merged_pool.auth_format,
            str(provider_config.name),
            pool_type.value,
        )

        # Resolve rotation
        base_rotation = (
            merged_pool.rotation
            if merged_pool.rotation is not None
            else RotationConfig()
        )
        rotation = RotationConfig(
            rotation_flag=bool(base_rotation.rotation_flag),
            sticky=base_rotation.sticky,
        )

        # Resolve supported params and required system tokens in param_order
        supported_main_params = frozenset(merged_pool.supported_main_params or ())
        supported_extra_params = frozenset(merged_pool.supported_extra_params or ())
        required_order_tokens = set(supported_main_params | supported_extra_params)
        if rotation.rotation_flag:
            required_order_tokens.add("rotation_flag")
        if rotation.sticky is not None:
            if rotation.sticky.strategy in (
                StickyStrategy.SESSION_ID,
                StickyStrategy.NUMERIC_SESSION_ID,
            ):
                required_order_tokens.add(rotation.sticky.param_name)
            if (
                rotation.sticky.ip_lock is not None
                and rotation.sticky.ip_lock.iplock_flag
            ):
                required_order_tokens.add("iplock_flag")
        missing_supported = required_order_tokens - set(auth_format.param_order)
        if missing_supported:
            missing_str = ", ".join(sorted(missing_supported))
            raise ConfigurationError(
                f"Supported parameter(s) missing from param_order for provider "
                f"'{provider_config.name!s}', pool '{pool_type.value}': {missing_str}."
            )

        _validate_param_relations_config(
            auth_format.all_params,
            str(provider_config.name),
            pool_type.value,
        )
        _validate_resolved_pool_invariants(
            auth_format,
            rotation,
            str(provider_config.name),
            pool_type.value,
        )

        resolved = ResolvedPoolConfig(
            ports=merged_pool.ports,
            auth_format=auth_format,
            rotation=rotation,
            supported_main_params=supported_main_params,
            supported_extra_params=supported_extra_params,
            hosts=merged_pool.hosts,
        )
        _POOL_CACHE[pool_cache_key] = (
            _make_pool_cache_ref(provider_config, pool_cache_key),
            resolved,
        )
        return resolved


def clear_config_cache() -> None:
    """Clear in-memory configuration cache."""
    with _CONFIG_LOCK:
        _POOL_CACHE.clear()
        _CONFIG_CACHE.clear()
