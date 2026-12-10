"""Core builder engine for proxy credentials and connection parameters."""

import math
import secrets
import string
import warnings
from collections.abc import Mapping
from datetime import timedelta
from types import MappingProxyType
from typing import Any

from prostor.converters import apply_converter
from prostor.exceptions import (
    ConfigurationError,
    UnsupportedParameterError,
    UnsupportedParameterWarning,
    ValidationError,
)
from prostor.models import (
    AuthFormatConfig,
    AuthTarget,
    BuildRequest,
    GeneratedProxy,
    ParamRuleConfig,
    ParamStyle,
    ProviderConfig,
    ResolvedPoolConfig,
    StickyStrategy,
)

_SECONDS_PER_MINUTE = 60
_SECONDS_PER_HOUR = 3600
_SECONDS_PER_DAY = 86_400
_MIN_DAYS_FOR_DAY_UNIT = 2
_MINUTE_ROUNDING_CONVERTERS = frozenset({"timedelta_to_minutes", "timedelta_to_dhm"})
_SECOND_ROUNDING_CONVERTERS = frozenset(
    {"timedelta_to_hms", "timedelta_to_seconds", "timedelta_to_composite_hms"}
)


def _effective_range_lifetime(
    lifetime: timedelta, converters: tuple[str, ...]
) -> timedelta:
    """Normalize lifetime to match converter rounding before range comparison."""
    if _MINUTE_ROUNDING_CONVERTERS.intersection(converters):
        return timedelta(minutes=math.ceil(lifetime.total_seconds() / 60))
    return (
        timedelta(seconds=math.ceil(lifetime.total_seconds()))
        if _SECOND_ROUNDING_CONVERTERS.intersection(converters)
        else lifetime
    )


def _format_duration(td: timedelta) -> str:
    """Format duration timedelta into concise readable string (e.g. '10s', '1m', '24h', '7d').

    Note:
        This helper is specifically intended for human-readable error and warning
        messages (supporting day units 'd'). For credential auth token converters,
        see prostor.converters.transform_timedelta_to_hms.

    Args:
        td: Duration as datetime.timedelta.

    Returns:
        Formatted duration string.
    """
    total_seconds = math.ceil(td.total_seconds())
    if (
        total_seconds > 0
        and total_seconds % _SECONDS_PER_DAY == 0
        and total_seconds >= _SECONDS_PER_DAY * _MIN_DAYS_FOR_DAY_UNIT
    ):
        return f"{total_seconds // _SECONDS_PER_DAY}d"
    if total_seconds > 0 and total_seconds % _SECONDS_PER_HOUR == 0:
        return f"{total_seconds // _SECONDS_PER_HOUR}h"
    if total_seconds > 0 and total_seconds % _SECONDS_PER_MINUTE == 0:
        return f"{total_seconds // _SECONDS_PER_MINUTE}m"
    return f"{total_seconds}s"


def _validate_lifetime_range(
    rule: ParamRuleConfig,
    lifetime: timedelta,
    provider_name: str,
    pool_type: str,
    is_strict: bool,
) -> None:
    """Validate that requested lifetime duration is within supported provider boundaries."""
    check_lifetime = _effective_range_lifetime(lifetime, rule.converters or ())
    is_under = rule.min_lifetime is not None and check_lifetime < rule.min_lifetime
    is_over = rule.max_lifetime is not None and check_lifetime > rule.max_lifetime
    if not (is_under or is_over):
        return

    min_str = _format_duration(rule.min_lifetime) if rule.min_lifetime else "unlimited"
    max_str = _format_duration(rule.max_lifetime) if rule.max_lifetime else "unlimited"
    req_str = _format_duration(lifetime)
    msg = (
        f"Lifetime value '{req_str}' is out of supported range [{min_str}, {max_str}] "
        f"for provider '{provider_name}', pool '{pool_type}'."
    )
    if is_strict:
        raise UnsupportedParameterError(msg)
    # stacklevel=4 unwinds: warnings.warn -> _validate_lifetime_range -> build_proxy -> RotatingProxyProvider.get_proxy()
    warnings.warn(
        f"{msg} It will be used as-is.",
        category=UnsupportedParameterWarning,
        stacklevel=4,
    )


def _validate_ip_lock_request(
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
) -> None:
    """Validate ip_lock criteria against pool configuration and parameter constraints."""
    if not request.is_ip_lock:
        return

    if not request.is_sticky:
        raise ValidationError("Parameter 'ip_lock' requires 'sticky=True'.")

    sticky_cfg = resolved_pool.rotation.sticky
    if sticky_cfg is None or sticky_cfg.ip_lock is None:
        msg = (
            f"Parameter 'ip_lock' is not supported by provider "
            f"'{provider_config.name!s}' for pool '{request.pool_type.value}'."
        )
        if request.is_strict:
            raise UnsupportedParameterError(msg)
        # stacklevel=5 unwinds: warnings.warn -> _validate_ip_lock_request -> _validate_request -> build_proxy -> RotatingProxyProvider.get_proxy()
        warnings.warn(
            f"{msg} Default sticky session without IP lock will be used.",
            category=UnsupportedParameterWarning,
            stacklevel=5,
        )


def _validate_lifetime_request(
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
) -> None:
    """Validate requested session lifetime against supported boundaries."""
    if not (request.is_sticky and request.lifetime is not None):
        return

    if "lifetime" not in resolved_pool.supported_params:
        if request.is_strict:
            raise UnsupportedParameterError(
                f"Parameter 'lifetime' is not supported by provider '{provider_config.name!s}' for pool '{request.pool_type.value}'."
            )
        # stacklevel=5 unwinds: warnings.warn -> _validate_lifetime_request -> _validate_request -> build_proxy -> RotatingProxyProvider.get_proxy()
        warnings.warn(
            f"Parameter 'lifetime' is not supported by provider '{provider_config.name!s}' "
            f"for pool '{request.pool_type.value}'. Default session duration will be used.",
            category=UnsupportedParameterWarning,
            stacklevel=5,
        )
    else:
        rule = resolved_pool.auth_format.all_params.get("lifetime")
        if rule:
            _validate_lifetime_range(
                rule=rule,
                lifetime=request.lifetime,
                provider_name=str(provider_config.name),
                pool_type=request.pool_type.value,
                is_strict=request.is_strict,
            )


def _validate_request(
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
) -> None:
    """Validate protocol, sticky support, lifetime, and mandatory country targeting."""
    if request.protocol not in provider_config.supported_protocols:
        raise UnsupportedParameterError(
            f"Protocol '{request.protocol.value}' is not supported by provider '{provider_config.name!s}'."
        )

    if request.is_sticky and resolved_pool.rotation.sticky is None:
        raise UnsupportedParameterError(
            f"Sticky sessions are not supported by provider '{provider_config.name!s}' for pool '{request.pool_type.value}'."
        )

    _validate_ip_lock_request(provider_config, resolved_pool, request)
    _validate_lifetime_request(provider_config, resolved_pool, request)

    if request.country is not None and "country" not in resolved_pool.supported_params:
        raise UnsupportedParameterError(
            f"Parameter 'country' is not supported by provider '{provider_config.name!s}' for pool '{request.pool_type.value}'."
        )


def _check_param_constraints(
    param_name: str,
    param_val: Any,
    rule: ParamRuleConfig | None,
    request: BuildRequest,
    provider_name: str,
) -> bool:
    """Validate allowed_countries and allowed_values constraints for an optional parameter."""
    if rule and rule.allowed_countries:
        if request.country is None:
            norm_country = None
        elif hasattr(request.country, "alpha_2"):
            norm_country = request.country.alpha_2.lower()
        else:
            norm_country = str(request.country).lower()

        if norm_country is None or norm_country not in rule.allowed_countries:
            allowed_str = ", ".join(rule.allowed_countries)
            req_str = (
                request.country.name
                if hasattr(request.country, "name")
                else str(request.country)
            )
            if request.is_strict:
                raise UnsupportedParameterError(
                    f"Parameter '{param_name}' is only supported for countries: "
                    f"{allowed_str} (requested: {req_str})."
                )
            # stacklevel=4 unwinds: warnings.warn -> _check_param_constraints -> _collect_active_params -> build_proxy -> RotatingProxyProvider.get_proxy()
            warnings.warn(
                f"Parameter '{param_name}' is only supported for countries: "
                f"{allowed_str} (requested: {req_str}). It will be ignored.",
                category=UnsupportedParameterWarning,
                stacklevel=4,
            )
            return False

    if rule and rule.allowed_values:
        val_str = (
            str(param_val.value).lower()
            if hasattr(param_val, "value")
            else str(param_val).lower()
        )
        if val_str not in rule.allowed_values:
            allowed_str = ", ".join(rule.allowed_values)
            if request.is_strict:
                raise UnsupportedParameterError(
                    f"Value '{val_str}' for parameter '{param_name}' is not supported by provider "
                    f"'{provider_name}' for pool '{request.pool_type.value}'. Allowed values: {allowed_str}."
                )
            # stacklevel=4 unwinds: warnings.warn -> _check_param_constraints -> _collect_active_params -> build_proxy -> RotatingProxyProvider.get_proxy()
            warnings.warn(
                f"Value '{val_str}' for parameter '{param_name}' is not supported by provider "
                f"'{provider_name}' for pool '{request.pool_type.value}'. It will be ignored.",
                category=UnsupportedParameterWarning,
                stacklevel=4,
            )
            return False

    return True


def _resolve_lifetime(
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
) -> timedelta | None:
    """Determine effective sticky lifetime if supported."""
    if not request.is_sticky or "lifetime" not in resolved_pool.supported_params:
        return None

    return request.lifetime


def _apply_param_defaults(
    resolved_pool: ResolvedPoolConfig,
    active_params: dict[str, Any],
) -> None:
    """Populate default values for omitted supported parameters."""
    for param_name, rule in resolved_pool.auth_format.all_params.items():
        if (
            param_name not in active_params
            and rule.default is not None
            and param_name in resolved_pool.supported_params
        ):
            active_params[param_name] = rule.default


def _collect_main_params(
    raw_optional: dict[str, Any],
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
    active_params: dict[str, Any],
) -> None:
    """Validate and collect standard optional parameters.

    Args:
        raw_optional: Mapping of standard parameter names to requested values.
        provider_config: Provider configuration.
        resolved_pool: Resolved pool configuration.
        request: Proxy build request.
        active_params: Output dictionary accumulating active parameters.
    """
    for param_name, param_val in raw_optional.items():
        if param_val is None:
            continue
        if param_name not in resolved_pool.supported_main_params:
            if request.is_strict:
                raise UnsupportedParameterError(
                    f"Parameter '{param_name}' is not supported by provider '{provider_config.name!s}' "
                    f"for pool '{request.pool_type.value}'."
                )
            # stacklevel=5 unwinds: warnings.warn -> _collect_main_params -> _collect_active_params -> build_proxy -> RotatingProxyProvider.get_proxy()
            warnings.warn(
                f"Parameter '{param_name}' is not supported by provider '{provider_config.name!s}' "
                f"for pool '{request.pool_type.value}'. It will be ignored.",
                category=UnsupportedParameterWarning,
                stacklevel=5,
            )
            continue

        rule = resolved_pool.auth_format.all_params.get(param_name)
        if _check_param_constraints(
            param_name=param_name,
            param_val=param_val,
            rule=rule,
            request=request,
            provider_name=str(provider_config.name),
        ):
            active_params[param_name] = param_val


def _collect_extra_params(
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
    active_params: dict[str, Any],
) -> None:
    """Validate and collect extra parameters.

    Args:
        provider_config: Provider configuration.
        resolved_pool: Resolved pool configuration.
        request: Proxy build request.
        active_params: Output dictionary accumulating active parameters.
    """
    for param_name, param_val in request.extra_params.items():
        if param_name not in resolved_pool.supported_extra_params:
            if request.is_strict:
                raise UnsupportedParameterError(
                    f"Extra parameter '{param_name}' is not supported by provider '{provider_config.name!s}' "
                    f"for pool '{request.pool_type.value}'."
                )
            # stacklevel=5 unwinds: warnings.warn -> _collect_extra_params -> _collect_active_params -> build_proxy -> RotatingProxyProvider.get_proxy()
            warnings.warn(
                f"Extra parameter '{param_name}' is not supported by provider '{provider_config.name!s}' "
                f"for pool '{request.pool_type.value}'. It will be ignored.",
                category=UnsupportedParameterWarning,
                stacklevel=5,
            )
            continue

        rule = resolved_pool.auth_format.all_params.get(param_name)
        if _check_param_constraints(
            param_name=param_name,
            param_val=param_val,
            rule=rule,
            request=request,
            provider_name=str(provider_config.name),
        ):
            active_params[param_name] = param_val


def _validate_param_relations(
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
    active_params: dict[str, Any],
    active_conditions: set[str],
) -> None:
    """Validate requires and incompatible_with constraints for active user parameters."""
    all_params = resolved_pool.auth_format.all_params
    seen_conflicts: set[frozenset[str]] = set()
    provider_name = str(provider_config.name)
    pool_name = request.pool_type.value

    for param_name in active_params:
        if param_name not in active_conditions:
            continue
        rule = all_params.get(param_name)
        if rule is None:
            continue

        missing = [req for req in (rule.requires or ()) if req not in active_conditions]
        if missing:
            missing_str = ", ".join(f"'{m}'" for m in missing)
            msg = (
                f"Parameter '{param_name}' requires {missing_str} to be active "
                f"for provider '{provider_name}', pool '{pool_name}'."
            )
            if request.is_strict:
                raise UnsupportedParameterError(msg)
            # stacklevel=5 unwinds: warnings.warn -> _validate_param_relations -> _collect_active_params -> build_proxy -> RotatingProxyProvider.get_proxy()
            warnings.warn(
                f"{msg} It will be used as-is.",
                category=UnsupportedParameterWarning,
                stacklevel=5,
            )

        for target in rule.incompatible_with or ():
            if target not in active_conditions:
                continue
            pair = frozenset((param_name, target))
            if pair in seen_conflicts:
                continue
            seen_conflicts.add(pair)
            msg = (
                f"Parameters '{param_name}' and '{target}' cannot be used together "
                f"for provider '{provider_name}', pool '{pool_name}'."
            )
            if request.is_strict:
                raise UnsupportedParameterError(msg)
            # stacklevel=5 unwinds: warnings.warn -> _validate_param_relations -> _collect_active_params -> build_proxy -> RotatingProxyProvider.get_proxy()
            warnings.warn(
                f"{msg} Both will be used as-is.",
                category=UnsupportedParameterWarning,
                stacklevel=5,
            )


def _collect_active_params(
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
) -> dict[str, Any]:
    """Collect, filter, and normalize all active parameters for proxy construction."""
    active_params: dict[str, Any] = {}
    auth_fmt = resolved_pool.auth_format

    # Add credentials token if present in param_order
    if auth_fmt.target == AuthTarget.USERNAME and "user" in auth_fmt.param_order:
        active_params["user"] = "" if request.username is None else request.username
    elif auth_fmt.target == AuthTarget.PASSWORD and "passw" in auth_fmt.param_order:
        active_params["passw"] = "" if request.password is None else request.password

    if request.country is not None:
        active_params["country"] = request.country

    raw_optional: dict[str, Any] = {
        "continent": request.continent,
        "state": request.state,
        "city": request.city,
        "asn": request.asn,
        "zip_code": request.zip_code,
        "os": request.os,
        "ip_version": request.ip_version,
    }

    _collect_main_params(
        raw_optional, provider_config, resolved_pool, request, active_params
    )
    _collect_extra_params(provider_config, resolved_pool, request, active_params)

    effective_lifetime = _resolve_lifetime(resolved_pool, request)
    if effective_lifetime is not None:
        active_params["lifetime"] = effective_lifetime

    _apply_param_defaults(resolved_pool, active_params)

    all_rules = resolved_pool.auth_format.all_params
    active_conditions: set[str] = set()
    for param_name, param_val in active_params.items():
        if param_name in ("user", "passw"):
            continue
        rule = all_rules.get(param_name)
        if rule is not None and rule.style == ParamStyle.KEY_ONLY and not param_val:
            continue
        active_conditions.add(param_name)
    active_conditions.add(f"protocol:{request.protocol.value}")
    if request.is_sticky:
        active_conditions.add("sticky")
        sticky_cfg = resolved_pool.rotation.sticky
        if (
            request.is_ip_lock
            and sticky_cfg is not None
            and sticky_cfg.ip_lock is not None
        ):
            active_conditions.add("ip_lock")

    _validate_param_relations(
        provider_config, resolved_pool, request, active_params, active_conditions
    )

    return active_params


def _resolve_bound_pair(
    sticky_range: tuple[int, int] | None,
    default_min: int | None,
    default_max: int | None,
) -> tuple[int | None, int | None]:
    """Resolve effective [min, max] bounds using optional sticky_range override."""
    if sticky_range is not None:
        return sticky_range
    return default_min, default_max


def _resolve_session(
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
    active_params: dict[str, Any],
) -> int | None:
    """Resolve session tokens or dynamic gateway port for sticky and rotating modes."""
    if not request.is_sticky:
        if resolved_pool.rotation.rotation_flag:
            rule = resolved_pool.auth_format.all_params.get("rotation_flag")
            active_params["rotation_flag"] = (
                rule.default if (rule and rule.default is not None) else True
            )
        return None

    sticky_cfg = resolved_pool.rotation.sticky
    assert (
        sticky_cfg is not None
    )  # type narrowing for ty (guaranteed by _validate_request)

    is_ip_lock_active = request.is_ip_lock and sticky_cfg.ip_lock is not None

    if is_ip_lock_active and sticky_cfg.ip_lock and sticky_cfg.ip_lock.iplock_flag:
        rule = resolved_pool.auth_format.all_params.get("iplock_flag")
        active_params["iplock_flag"] = (
            rule.default if (rule and rule.default is not None) else True
        )

    if sticky_cfg.strategy == StickyStrategy.SESSION_ID:
        token_chars = string.ascii_letters + string.digits
        session_token = "".join(
            secrets.choice(token_chars) for _ in range(sticky_cfg.id_length)
        )
        active_params[sticky_cfg.param_name] = session_token
        return None

    if sticky_cfg.strategy == StickyStrategy.PORT_RANGE:
        min_p, max_p = _resolve_bound_pair(
            request.sticky_range, sticky_cfg.min_port, sticky_cfg.max_port
        )
        if min_p is None or max_p is None or min_p > max_p:
            raise ConfigurationError(
                f"Invalid port range [{min_p}, {max_p}] for provider '{provider_config.name!s}'."
            )
        return min_p + secrets.randbelow(max_p - min_p + 1)

    if sticky_cfg.strategy == StickyStrategy.NUMERIC_SESSION_ID:
        eff_min, eff_max = _resolve_bound_pair(
            request.sticky_range, sticky_cfg.min_session_id, sticky_cfg.max_session_id
        )
        if eff_min is None or eff_max is None or eff_min > eff_max:
            raise ConfigurationError(
                f"Sticky session ID range [{eff_min}, {eff_max}] is invalid or not configured "
                f"for provider '{provider_config.name!s}', pool '{request.pool_type.value}'. "
                "Please specify 'sticky_range' in RotatingProxyProvider."
            )
        selected_id = eff_min + secrets.randbelow(eff_max - eff_min + 1)
        active_params[sticky_cfg.param_name] = str(selected_id)
        return None

    return None


def _convert_param_value(
    raw_val: Any,
    rule: ParamRuleConfig | None,
    context: Mapping[str, Any] | None = None,
) -> str:
    """Apply default or sequential converter chain to transform parameter value."""
    if rule and rule.default is not None and raw_val == rule.default:
        return rule.default
    if rule and rule.converters:
        val: Any = raw_val
        for conv_name in rule.converters:
            val = apply_converter(conv_name, val, context=context)
        return str(val)
    return str(raw_val)


def _format_tokens(
    auth_fmt: AuthFormatConfig,
    active_params: dict[str, Any],
    resolved_pool: ResolvedPoolConfig | None = None,
    request: BuildRequest | None = None,
) -> list[str]:
    """Format active parameters into serialized auth tokens according to param_order."""
    tokens: list[str] = []
    sticky_cfg = (
        resolved_pool.rotation.sticky
        if resolved_pool and resolved_pool.rotation
        else None
    )
    is_ip_lock_active = (
        request is not None
        and request.is_ip_lock
        and sticky_cfg is not None
        and sticky_cfg.ip_lock is not None
    )
    session_param_name = sticky_cfg.param_name if sticky_cfg else "session"
    context = MappingProxyType(active_params)

    for param_name in auth_fmt.param_order:
        if param_name not in active_params:
            continue
        raw_val = active_params[param_name]
        rule = auth_fmt.all_params.get(param_name)

        style = (
            rule.style if (rule and rule.style is not None) else auth_fmt.default_style
        )
        key = rule.key if (rule and rule.key) else param_name
        kv_sep = (
            rule.kv_separator if (rule and rule.kv_separator) else auth_fmt.kv_separator
        )

        if (
            is_ip_lock_active
            and param_name == session_param_name
            and sticky_cfg
            and sticky_cfg.ip_lock
            and sticky_cfg.ip_lock.session_key
        ):
            key = sticky_cfg.ip_lock.session_key

        if style == ParamStyle.KEY_ONLY:
            if not raw_val:
                continue
            tokens.append(key)
        elif style == ParamStyle.VALUE_ONLY:
            converted_val = _convert_param_value(raw_val, rule, context=context)
            tokens.append(converted_val)
        else:  # ParamStyle.KV
            converted_val = _convert_param_value(raw_val, rule, context=context)
            prefix_str = f"{key}{kv_sep}"
            if param_name in ("user", "passw") and converted_val.startswith(prefix_str):
                tokens.append(converted_val)
            else:
                tokens.append(f"{prefix_str}{converted_val}")

    return tokens


def _assemble_credentials(
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
    active_params: dict[str, Any],
) -> tuple[str, str]:
    """Assemble final formatted username and password credentials."""
    auth_fmt = resolved_pool.auth_format
    tokens = _format_tokens(
        auth_fmt,
        active_params,
        resolved_pool=resolved_pool,
        request=request,
    )
    separator = auth_fmt.separator if auth_fmt.separator is not None else "-"
    if (
        auth_fmt.base_separator is not None
        and len(tokens) > 1
        and auth_fmt.param_order
        and auth_fmt.param_order[0] in ("user", "passw")
        and auth_fmt.param_order[0] in active_params
    ):
        formatted_target = (
            f"{tokens[0]}{auth_fmt.base_separator}{separator.join(tokens[1:])}"
        )
    else:
        formatted_target = separator.join(tokens)

    base_username = "" if request.username is None else request.username
    base_password = "" if request.password is None else request.password
    final_username = (
        formatted_target if auth_fmt.target == AuthTarget.USERNAME else base_username
    )
    final_password = (
        base_password if auth_fmt.target == AuthTarget.USERNAME else formatted_target
    )
    return final_username, final_password


def _resolve_endpoint(
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
    selected_port: int | None,
) -> tuple[str, int]:
    """Resolve final gateway host and port."""
    if request.host_override is not None:
        final_host = request.host_override
    elif request.protocol.value in resolved_pool.hosts:
        final_host = resolved_pool.hosts[request.protocol.value]
    elif "default" in resolved_pool.hosts:
        final_host = resolved_pool.hosts["default"]
    else:
        raise ConfigurationError(
            f"Host is not defined for provider '{provider_config.name!s}', pool '{request.pool_type.value}'."
        )

    if not final_host:
        raise ConfigurationError(
            f"Host is not defined for provider '{provider_config.name!s}', pool '{request.pool_type.value}'."
        )

    if selected_port is not None:
        final_port = selected_port
    elif request.port_override is not None:
        final_port = request.port_override
    elif request.protocol.value in resolved_pool.ports:
        final_port = resolved_pool.ports[request.protocol.value]
    elif "default" in resolved_pool.ports:
        final_port = resolved_pool.ports["default"]
    else:
        raise ConfigurationError(
            f"No port available for protocol '{request.protocol.value}' in provider '{provider_config.name!s}'."
        )

    return final_host, final_port


def _extract_applied_extra_params(
    resolved_pool: ResolvedPoolConfig,
    active_params: dict[str, Any],
) -> dict[str, Any]:
    """Extract extra parameters that were actually formatted into credentials."""
    auth_fmt = resolved_pool.auth_format
    all_rules = auth_fmt.all_params
    applied: dict[str, Any] = {}
    for key in resolved_pool.supported_extra_params:
        if key not in active_params:
            continue
        val = active_params[key]
        rule = all_rules.get(key)
        style = (
            rule.style if (rule and rule.style is not None) else auth_fmt.default_style
        )
        if style == ParamStyle.KEY_ONLY and not val:
            continue
        applied[key] = val
    return applied


def build_proxy(
    provider_config: ProviderConfig,
    resolved_pool: ResolvedPoolConfig,
    request: BuildRequest,
) -> GeneratedProxy:
    """Build and format proxy connection details according to provider rules.

    Args:
        provider_config: Root provider configuration specification.
        resolved_pool: Resolved pool configuration with effective properties.
        request: Connection and parameter criteria encapsulated in BuildRequest.

    Returns:
        Structured GeneratedProxy object with connection details and applied metadata.

    Raises:
        UnsupportedParameterError: If a mandatory parameter or restricted
            combination is not supported.
        ConfigurationError: If no port or host can be determined.
    """
    _validate_request(provider_config, resolved_pool, request)
    active_params = _collect_active_params(provider_config, resolved_pool, request)
    selected_port = _resolve_session(
        provider_config, resolved_pool, request, active_params
    )
    final_username, final_password = _assemble_credentials(
        provider_config, resolved_pool, request, active_params
    )
    final_host, final_port = _resolve_endpoint(
        provider_config, resolved_pool, request, selected_port
    )

    sticky_cfg = resolved_pool.rotation.sticky
    effective_ip_lock = bool(
        request.is_ip_lock and sticky_cfg is not None and sticky_cfg.ip_lock is not None
    )
    session_id: str | None = None
    if (
        request.is_sticky
        and sticky_cfg is not None
        and sticky_cfg.strategy
        in (StickyStrategy.SESSION_ID, StickyStrategy.NUMERIC_SESSION_ID)
    ):
        session_id = str(active_params[sticky_cfg.param_name])

    return GeneratedProxy(
        host=final_host,
        port=final_port,
        protocol=request.protocol,
        remote_dns=request.remote_dns,
        username=final_username,
        password=final_password,
        provider_name=provider_config.name,
        proxy_pool=request.pool_type,
        base_username=request.username,
        base_password=request.password,
        sticky=request.is_sticky,
        ip_lock=effective_ip_lock,
        lifetime=active_params.get("lifetime"),
        session_id=session_id,
        continent=active_params.get("continent"),
        country=active_params.get("country"),
        state=active_params.get("state"),
        city=active_params.get("city"),
        zip_code=active_params.get("zip_code"),
        asn=active_params.get("asn"),
        os=active_params.get("os"),
        ip_version=active_params.get("ip_version"),
        extra_params=_extract_applied_extra_params(resolved_pool, active_params),
    )
