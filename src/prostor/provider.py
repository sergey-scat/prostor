"""Facade class for rotating proxy providers."""

import warnings
from collections.abc import Mapping
from datetime import timedelta
from types import MappingProxyType
from typing import Any, Self

from proxy_string import ProxyServerProtocol

from prostor.builder import build_proxy
from prostor.config import (
    load_custom_provider_config,
    load_provider_config,
    resolve_pool_config,
)
from prostor.enums import (
    ProxyPoolType,
    ProxyProviderName,
)
from prostor.exceptions import (
    UnsupportedParameterError,
    UnsupportedParameterWarning,
    UnsupportedPoolError,
    ValidationError,
)
from prostor.models import (
    AuthTarget,
    BuildRequest,
    GeneratedProxy,
    PoolCapabilities,
    ProviderConfig,
    StickyConfig,
    StickyStrategy,
)
from prostor.types import (
    ConfigPathInput,
    ContinentInput,
    CountryInput,
    IPVersionInput,
    LifetimeInput,
    OSInput,
    ProviderNameInput,
    ProxyPoolInput,
    RotatingProtocolInput,
    StateInput,
    StickyRangeInput,
)
from prostor.validators import (
    validate_asn,
    validate_bool,
    validate_city,
    validate_continent,
    validate_country,
    validate_ip_version,
    validate_lifetime,
    validate_os,
    validate_port,
    validate_protocol,
    validate_state,
    validate_sticky_range,
    validate_zip_code,
)


def _validate_credential(
    value: Any,
    *,
    field_name: str,
    required: bool,
    provider_name: ProxyProviderName | str,
    pool_type: ProxyPoolType,
) -> str | None:
    """Validate optional/required credential field according to pool auth rules."""
    if value is not None and not isinstance(value, str):
        raise ValidationError(
            f"{field_name} must be a string or None, got {type(value).__name__}."
        )
    if required and (not value or not value.strip()):
        raise ValidationError(
            f"{field_name} is required and cannot be empty for provider "
            f"'{provider_name!s}' pool '{pool_type.value}'."
        )
    return value


def _validate_host_override(value: Any) -> str | None:
    """Validate optional custom gateway host override."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(
            f"host_override must be a string or None, got {type(value).__name__}."
        )
    clean_val = value.strip()
    if not clean_val:
        raise ValidationError("host_override cannot be empty.")
    return clean_val


def _validate_extra_params_mapping(value: Any) -> Mapping[str, Any] | None:
    """Validate optional extra_params argument is a Mapping or None."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValidationError(
            f"extra_params must be a mapping or None, got {type(value).__name__}."
        )
    return value


def _resolve_sticky_range(
    sticky_range: StickyRangeInput | None,
    *,
    sticky_config: StickyConfig | None,
    provider_name: ProxyProviderName | str,
    pool_type: ProxyPoolType,
    strict: bool,
) -> tuple[int, int] | None:
    """Validate sticky_range according to the resolved pool's sticky strategy."""
    if sticky_range is None:
        return None

    if sticky_config is None or sticky_config.strategy not in (
        StickyStrategy.PORT_RANGE,
        StickyStrategy.NUMERIC_SESSION_ID,
    ):
        msg = (
            f"Parameter 'sticky_range' is not supported by provider '{provider_name!s}' "
            f"for pool '{pool_type.value}'."
        )
        if strict:
            raise UnsupportedParameterError(msg)
        # stacklevel=4 unwinds: warnings.warn -> _resolve_sticky_range -> _initialize -> RotatingProxyProvider.__init__/from_config()
        warnings.warn(
            f"{msg} It will be ignored.",
            category=UnsupportedParameterWarning,
            stacklevel=4,
        )
        return None

    return validate_sticky_range(sticky_range, sticky_config=sticky_config)


class RotatingProxyProvider:
    """Unified provider interface for generating rotating and sticky proxy connections.

    Attributes:
        provider_name: Target proxy provider name (ProxyProviderName for built-ins, str for custom).
        proxy_pool: Target proxy pool type (residential, mobile, datacenter, isp).
        username: Optional base proxy account username.
        password: Optional base proxy account password.
        protocol: Default connection protocol when omitted in get_proxy().
        lifetime: Optional default sticky session lifetime when omitted in get_proxy().
        extra_params: Read-only mapping view of default provider-specific extra parameters.
        host_override: Optional custom gateway host override.
        port_override: Optional custom rotating gateway port override.
        sticky_range: Optional normalized range tuple (min, max) for sticky sessions.
        strict: Whether strict validation mode is enabled by default.
        remote_dns: Whether remote DNS resolution is enabled by default for SOCKS5 proxies.
        is_custom_provider: Whether the provider was loaded from a custom YAML file.
        capabilities: Read-only PoolCapabilities object describing supported pool features.
    """

    def __init__(
        self,
        provider_name: ProviderNameInput,
        proxy_pool: ProxyPoolInput,
        username: str | None = None,
        password: str | None = None,
        *,
        protocol: RotatingProtocolInput = ProxyServerProtocol.HTTP,
        lifetime: LifetimeInput | None = None,
        extra_params: Mapping[str, Any] | None = None,
        host_override: str | None = None,
        port_override: int | None = None,
        sticky_range: StickyRangeInput | None = None,
        strict: bool = True,
        remote_dns: bool = True,
    ) -> None:
        """Initialize RotatingProxyProvider for a built-in proxy provider.

        Args:
            provider_name: Built-in provider name enum or case-insensitive string.
            proxy_pool: Proxy pool type enum or case-insensitive string.
            username: Account username (required unless unused by the pool's auth format).
            password: Account password (required unless unused by the pool's auth format).
            protocol: Default protocol used when omitted in get_proxy(). Defaults to HTTP.
            lifetime: Optional default sticky session lifetime used when omitted in
                get_proxy() or get_sticky(). Defaults to None (uses the provider's service default).
            extra_params: Optional default provider-specific extra parameters for all calls.
            host_override: Optional gateway host override.
            port_override: Optional rotating gateway port override (1..65535). Does not
                override sticky ports selected via port_range strategy.
            sticky_range: Optional range for sticky sessions using numeric_session_id
                (int N for 1..N, or (min, max)) or port_range (int N for min_port..N,
                or (min, max)).
            strict: If True (default), raise UnsupportedParameterError when an
                unsupported parameter or constraint is encountered. If False,
                unsupported parameters emit UnsupportedParameterWarning and are ignored.
            remote_dns: Whether remote DNS resolution is enabled by default for SOCKS5
                proxies. Defaults to True. Ignored for HTTP/HTTPS protocols.

        Raises:
            UnsupportedPoolError: If proxy_pool is unknown or not supported by the provider.
            UnsupportedParameterError: If protocol or sticky_range is not supported by the provider/pool.
            ConfigurationError: If provider configuration cannot be loaded or resolved.
            ValidationError: If provider_name, credentials, protocol, lifetime, port_override,
                or sticky_range is invalid.
        """
        if isinstance(provider_name, ProxyProviderName):
            resolved_name = provider_name
        else:
            try:
                resolved_name = ProxyProviderName(str(provider_name).strip().lower())
            except ValueError as err:
                raise ValidationError(
                    f"Unknown proxy provider: '{provider_name}'."
                ) from err
        provider_config = load_provider_config(resolved_name)
        self._initialize(
            provider_name=resolved_name,
            provider_config=provider_config,
            proxy_pool=proxy_pool,
            username=username,
            password=password,
            protocol=protocol,
            lifetime=lifetime,
            extra_params=extra_params,
            host_override=host_override,
            port_override=port_override,
            sticky_range=sticky_range,
            strict=strict,
            remote_dns=remote_dns,
            is_custom_provider=False,
        )

    @classmethod
    def from_config(
        cls,
        config_path: ConfigPathInput,
        proxy_pool: ProxyPoolInput,
        username: str | None = None,
        password: str | None = None,
        *,
        protocol: RotatingProtocolInput = ProxyServerProtocol.HTTP,
        lifetime: LifetimeInput | None = None,
        extra_params: Mapping[str, Any] | None = None,
        host_override: str | None = None,
        port_override: int | None = None,
        sticky_range: StickyRangeInput | None = None,
        strict: bool = True,
        remote_dns: bool = True,
        reload: bool = False,
    ) -> Self:
        """Initialize RotatingProxyProvider from a custom provider YAML specification.

        Args:
            config_path: Path to custom provider YAML file (Path or string).
            proxy_pool: Proxy pool type enum or case-insensitive string.
            username: Account username (required unless unused by the pool's auth format).
            password: Account password (required unless unused by the pool's auth format).
            protocol: Default protocol used when omitted in get_proxy(). Defaults to HTTP.
            lifetime: Optional default sticky session lifetime used when omitted in
                get_proxy() or get_sticky(). Defaults to None (uses the provider's service default).
            extra_params: Optional default provider-specific extra parameters for all calls.
            host_override: Optional gateway host override.
            port_override: Optional rotating gateway port override (1..65535). Does not
                override sticky ports selected via port_range strategy.
            sticky_range: Optional range for sticky sessions using numeric_session_id
                (int N for 1..N, or (min, max)) or port_range (int N for min_port..N,
                or (min, max)).
            strict: If True (default), raise UnsupportedParameterError when an
                unsupported parameter or constraint is encountered. If False,
                unsupported parameters emit UnsupportedParameterWarning and are ignored.
            remote_dns: Whether remote DNS resolution is enabled by default for SOCKS5
                proxies. Defaults to True. Ignored for HTTP/HTTPS protocols.
            reload: If True, bypass the in-memory config cache and re-read config_path.

        Returns:
            Initialized RotatingProxyProvider instance configured from the custom file.

        Raises:
            UnsupportedPoolError: If proxy_pool is unknown or not supported by the provider.
            UnsupportedParameterError: If protocol or sticky_range is not supported by the provider/pool.
            ConfigurationError: If custom configuration cannot be loaded, fails validation,
                or attempts to use a built-in provider name.
            ValidationError: If credentials, protocol, lifetime, port_override,
                or sticky_range is invalid.
        """
        provider_config = load_custom_provider_config(config_path, reload=reload)
        instance = cls.__new__(cls)
        instance._initialize(
            provider_name=provider_config.name,
            provider_config=provider_config,
            proxy_pool=proxy_pool,
            username=username,
            password=password,
            protocol=protocol,
            lifetime=lifetime,
            extra_params=extra_params,
            host_override=host_override,
            port_override=port_override,
            sticky_range=sticky_range,
            strict=strict,
            remote_dns=remote_dns,
            is_custom_provider=True,
        )
        return instance

    def _initialize(
        self,
        *,
        provider_name: ProxyProviderName | str,
        provider_config: ProviderConfig,
        proxy_pool: ProxyPoolInput,
        username: str | None,
        password: str | None,
        protocol: RotatingProtocolInput,
        lifetime: LifetimeInput | None,
        extra_params: Mapping[str, Any] | None,
        host_override: str | None,
        port_override: int | None,
        sticky_range: StickyRangeInput | None,
        strict: bool,
        remote_dns: bool,
        is_custom_provider: bool,
    ) -> None:
        """Populate instance state and validate pool, credentials, and default protocol."""
        self._provider_name: ProxyProviderName | str = provider_name
        if isinstance(proxy_pool, ProxyPoolType):
            self._proxy_pool = proxy_pool
        else:
            try:
                self._proxy_pool = ProxyPoolType(str(proxy_pool).strip().lower())
            except ValueError as err:
                raise UnsupportedPoolError(
                    f"Unknown proxy pool type: '{proxy_pool}'."
                ) from err

        self._provider_config = provider_config
        self._resolved_pool = resolve_pool_config(
            self._provider_config, self._proxy_pool
        )

        auth_fmt = self._resolved_pool.auth_format
        requires_username = (
            auth_fmt.target == AuthTarget.PASSWORD or "user" in auth_fmt.param_order
        )
        requires_password = (
            auth_fmt.target == AuthTarget.USERNAME or "passw" in auth_fmt.param_order
        )

        self._username = _validate_credential(
            username,
            field_name="Username",
            required=requires_username,
            provider_name=self._provider_config.name,
            pool_type=self._proxy_pool,
        )
        self._password = _validate_credential(
            password,
            field_name="Password",
            required=requires_password,
            provider_name=self._provider_config.name,
            pool_type=self._proxy_pool,
        )

        self._lifetime = validate_lifetime(lifetime)
        self._host_override = _validate_host_override(host_override)
        self._port_override = validate_port(port_override)
        sticky_cfg = self._resolved_pool.rotation.sticky
        validated_strict = validate_bool(strict, field_name="strict")
        self._sticky_range = _resolve_sticky_range(
            sticky_range,
            sticky_config=sticky_cfg,
            provider_name=self._provider_config.name,
            pool_type=self._proxy_pool,
            strict=validated_strict,
        )
        validated_extra = _validate_extra_params_mapping(extra_params)
        self._extra_params: dict[str, Any] = (
            {k: v for k, v in validated_extra.items() if v is not None}
            if validated_extra
            else {}
        )
        self._extra_params_view: Mapping[str, Any] = MappingProxyType(
            self._extra_params
        )
        self._strict = validated_strict
        self._remote_dns = validate_bool(remote_dns, field_name="remote_dns")
        self._is_custom_provider = is_custom_provider

        self._protocol = validate_protocol(protocol)
        if self._protocol not in self._provider_config.supported_protocols:
            raise UnsupportedParameterError(
                f"Protocol '{self._protocol.value}' is not supported by provider "
                f"'{self._provider_config.name}'."
            )

        supports_lifetime = "lifetime" in self._resolved_pool.supported_params
        lifetime_rule = (
            self._resolved_pool.auth_format.all_params.get("lifetime")
            if supports_lifetime
            else None
        )
        sticky_bounds: tuple[int, int] | None = None
        if sticky_cfg is not None:
            if (
                sticky_cfg.strategy == StickyStrategy.PORT_RANGE
                and sticky_cfg.min_port is not None
                and sticky_cfg.max_port is not None
            ):
                sticky_bounds = (sticky_cfg.min_port, sticky_cfg.max_port)
            elif (
                sticky_cfg.strategy == StickyStrategy.NUMERIC_SESSION_ID
                and sticky_cfg.min_session_id is not None
                and sticky_cfg.max_session_id is not None
            ):
                sticky_bounds = (
                    sticky_cfg.min_session_id,
                    sticky_cfg.max_session_id,
                )

        self._capabilities = PoolCapabilities(
            params=self._resolved_pool.supported_params,
            main_params=self._resolved_pool.supported_main_params,
            extra_params=self._resolved_pool.supported_extra_params,
            protocols=self._provider_config.supported_protocols,
            pools=tuple(self._provider_config.pools.keys()),
            sticky_strategy=sticky_cfg.strategy if sticky_cfg is not None else None,
            supports_sticky=sticky_cfg is not None,
            supports_ip_lock=sticky_cfg is not None and sticky_cfg.ip_lock is not None,
            supports_lifetime=supports_lifetime,
            min_lifetime=lifetime_rule.min_lifetime if lifetime_rule else None,
            max_lifetime=lifetime_rule.max_lifetime if lifetime_rule else None,
            sticky_range_bounds=sticky_bounds,
        )

    @property
    def provider_name(self) -> ProxyProviderName | str:
        """Return target proxy provider name."""
        return self._provider_name

    @property
    def proxy_pool(self) -> ProxyPoolType:
        """Return target proxy pool type."""
        return self._proxy_pool

    @property
    def username(self) -> str | None:
        """Return base proxy account username, if provided."""
        return self._username

    @property
    def password(self) -> str | None:
        """Return base proxy account password, if provided."""
        return self._password

    @property
    def protocol(self) -> ProxyServerProtocol:
        """Return default connection protocol when omitted in get_proxy()."""
        return self._protocol

    @property
    def lifetime(self) -> timedelta | None:
        """Return default sticky session lifetime when omitted in get_proxy()."""
        return self._lifetime

    @property
    def extra_params(self) -> Mapping[str, Any]:
        """Return read-only mapping view of default provider-specific extra parameters."""
        return self._extra_params_view

    @property
    def host_override(self) -> str | None:
        """Return custom gateway host override, if configured."""
        return self._host_override

    @property
    def port_override(self) -> int | None:
        """Return custom rotating gateway port override, if configured."""
        return self._port_override

    @property
    def sticky_range(self) -> tuple[int, int] | None:
        """Return normalized (min, max) range for sticky sessions."""
        return self._sticky_range

    @property
    def is_custom_provider(self) -> bool:
        """Return whether the provider was loaded from a custom configuration file."""
        return self._is_custom_provider

    @property
    def strict(self) -> bool:
        """Return whether strict validation mode is enabled by default."""
        return self._strict

    @property
    def remote_dns(self) -> bool:
        """Whether remote DNS resolution is enabled by default for SOCKS5 proxies."""
        return self._remote_dns

    @property
    def capabilities(self) -> PoolCapabilities:
        """Return read-only PoolCapabilities describing supported pool features."""
        return self._capabilities

    def get_proxy(
        self,
        *,
        protocol: RotatingProtocolInput | None = None,
        sticky: bool = False,
        ip_lock: bool = False,
        lifetime: LifetimeInput | None = None,
        continent: ContinentInput | None = None,
        country: CountryInput | None = None,
        state: StateInput | None = None,
        city: str | None = None,
        zip_code: str | int | None = None,
        asn: int | str | None = None,
        os: OSInput | None = None,
        ip_version: IPVersionInput | None = None,
        extra_params: Mapping[str, Any] | None = None,
        strict: bool | None = None,
        remote_dns: bool | None = None,
    ) -> GeneratedProxy:
        """Generate proxy connection details with specified criteria.

        Args:
            protocol: Optional protocol override (HTTP, HTTPS, SOCKS5). Defaults to self.protocol.
            sticky: If True, keep sticky IP session; if False, rotate on each request. Defaults to False.
            ip_lock: If True, strictly lock exit node to prevent IP rotation during sticky session. Defaults to False.
            lifetime: Sticky session lifetime as integer (minutes), duration string
                (e.g. '30s', '10m', '2h', '3d', '1w'), or timedelta. Defaults to
                self.lifetime (which defaults to None, using the provider's
                service default).
            continent: Optional continent code or name (e.g. 'EU', 'Europe', Continent.EU).
            country: Optional country name, ISO code, or Country object.
            state: Optional state/territory inside the country, code, or Subdivision object.
            city: Optional city name.
            zip_code: Optional ZIP/postal code as string or positive integer.
            asn: Optional Autonomous System Number.
            os: Optional operating system targeting.
            ip_version: Optional IP version targeting (4, 6, 'ipv4', 'ipv6', or IPVersion).
            extra_params: Optional provider-specific extra parameters override.
                Passing None for a key resets that default extra parameter for this call.
            strict: Optional per-call override for strict validation mode. If omitted,
                defaults to self.strict.
            remote_dns: Optional per-call override for remote DNS resolution on SOCKS5
                proxies. If omitted, defaults to self.remote_dns. Ignored for HTTP/HTTPS.

        Returns:
            GeneratedProxy instance with ready-to-use URL, connection attributes,
            and applied targeting/session metadata.

        Raises:
            ValidationError: If protocol, continent, country, state, city, zip_code,
                lifetime, asn, os, ip_version, or ip_lock fail validation.
            UnsupportedParameterError: If protocol, sticky, ip_lock, lifetime, country,
                or a restricted conditional parameter combination is not supported.
            ConfigurationError: If connection attributes cannot be formatted.
        """
        resolved_protocol = (
            self._protocol if protocol is None else validate_protocol(protocol)
        )
        if not sticky and lifetime is not None:
            raise ValidationError("Parameter 'lifetime' requires 'sticky=True'.")

        validated_continent = validate_continent(continent)
        validated_country = validate_country(country)
        validated_state = validate_state(state, validated_country)
        validated_city = validate_city(city, validated_country)
        validated_zip_code = validate_zip_code(zip_code, validated_country)
        validated_lifetime = (
            validate_lifetime(lifetime) if lifetime is not None else self._lifetime
        )
        validated_asn = validate_asn(asn)
        validated_os = validate_os(os)
        validated_ip_version = validate_ip_version(ip_version)
        effective_strict = (
            self._strict
            if strict is None
            else validate_bool(strict, field_name="strict")
        )
        effective_remote_dns = (
            (
                self._remote_dns
                if remote_dns is None
                else validate_bool(remote_dns, field_name="remote_dns")
            )
            if resolved_protocol == ProxyServerProtocol.SOCKS5
            else False
        )
        validated_extra = _validate_extra_params_mapping(extra_params)
        merged_extra = {**self._extra_params, **(validated_extra or {})}
        effective_extra = {k: v for k, v in merged_extra.items() if v is not None}

        request = BuildRequest(
            pool_type=self._proxy_pool,
            username=self._username,
            password=self._password,
            protocol=resolved_protocol,
            is_sticky=sticky,
            is_ip_lock=ip_lock,
            lifetime=validated_lifetime,
            continent=validated_continent,
            country=validated_country,
            state=validated_state,
            city=validated_city,
            zip_code=validated_zip_code,
            asn=validated_asn,
            os=validated_os,
            ip_version=validated_ip_version,
            extra_params=effective_extra,
            host_override=self._host_override,
            port_override=self._port_override,
            sticky_range=self._sticky_range,
            is_strict=effective_strict,
            remote_dns=effective_remote_dns,
        )

        return build_proxy(
            provider_config=self._provider_config,
            resolved_pool=self._resolved_pool,
            request=request,
        )

    def get_sticky(
        self,
        *,
        protocol: RotatingProtocolInput | None = None,
        ip_lock: bool = False,
        lifetime: LifetimeInput | None = None,
        continent: ContinentInput | None = None,
        country: CountryInput | None = None,
        state: StateInput | None = None,
        city: str | None = None,
        zip_code: str | int | None = None,
        asn: int | str | None = None,
        os: OSInput | None = None,
        ip_version: IPVersionInput | None = None,
        extra_params: Mapping[str, Any] | None = None,
        strict: bool | None = None,
        remote_dns: bool | None = None,
    ) -> GeneratedProxy:
        """Generate sticky proxy connection details.

        Convenience wrapper around get_proxy(sticky=True, ...).

        Args:
            protocol: Optional protocol override (HTTP, HTTPS, SOCKS5). Defaults to self.protocol.
            ip_lock: If True, strictly lock exit node to prevent IP rotation during sticky session. Defaults to False.
            lifetime: Sticky session lifetime as integer (minutes), duration string
                (e.g. '30s', '10m', '2h', '3d', '1w'), or timedelta. Defaults to
                self.lifetime (which defaults to None, using the provider's
                service default).
            continent: Optional continent code or name (e.g. 'EU', 'Europe', Continent.EU).
            country: Optional country name, ISO code, or Country object.
            state: Optional state/territory inside the country, code, or Subdivision object.
            city: Optional city name.
            zip_code: Optional ZIP/postal code as string or positive integer.
            asn: Optional Autonomous System Number.
            os: Optional operating system targeting.
            ip_version: Optional IP version targeting (4, 6, 'ipv4', 'ipv6', or IPVersion).
            extra_params: Optional provider-specific extra parameters override.
                Passing None for a key resets that default extra parameter for this call.
            strict: Optional per-call override for strict validation mode.
            remote_dns: Optional per-call override for remote DNS resolution on SOCKS5
                proxies. Ignored for HTTP/HTTPS.

        Returns:
            GeneratedProxy instance with ready-to-use URL, connection attributes,
            and applied targeting/session metadata.

        Raises:
            ValidationError: If protocol, continent, country, state, city, zip_code,
                lifetime, asn, os, ip_version, or ip_lock fail validation.
            UnsupportedParameterError: If protocol, sticky, ip_lock, lifetime, country,
                or a restricted conditional parameter combination is not supported.
            ConfigurationError: If connection attributes cannot be formatted.
        """
        return self.get_proxy(
            protocol=protocol,
            sticky=True,
            ip_lock=ip_lock,
            lifetime=lifetime,
            continent=continent,
            country=country,
            state=state,
            city=city,
            zip_code=zip_code,
            asn=asn,
            os=os,
            ip_version=ip_version,
            extra_params=extra_params,
            strict=strict,
            remote_dns=remote_dns,
        )

    def __repr__(self) -> str:
        """Return developer-friendly representation with masked password."""
        masked_password = "'***'" if self._password is not None else "None"
        return (
            f"RotatingProxyProvider(provider_name={str(self._provider_name)!r}, "
            f"proxy_pool={self._proxy_pool.value!r}, "
            f"username={self._username!r}, "
            f"password={masked_password}, "
            f"protocol={self._protocol.value!r}, "
            f"strict={self._strict!r}, "
            f"is_custom_provider={self._is_custom_provider!r})"
        )
