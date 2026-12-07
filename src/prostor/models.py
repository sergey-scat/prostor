"""Data models for proxy configuration and generated proxy connections."""

from collections.abc import Mapping
from datetime import timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Any

import attrs
from proxy_string import ProxyServer
from pycountry import SubdivisionHierarchy as Subdivision
from pycountry.db import Country

from prostor.enums import (
    Continent,
    IPVersion,
    OSType,
    ProxyPoolType,
    ProxyProviderName,
    ProxyServerProtocol,
)
from prostor.exceptions import ConfigurationError


class ParamStyle(StrEnum):
    """Style of parameter serialization in authentication string."""

    KV = "kv"
    VALUE_ONLY = "value_only"
    KEY_ONLY = "key_only"


class AuthTarget(StrEnum):
    """Target component where parameters are attached."""

    USERNAME = "username"
    PASSWORD = "password"


class StickyStrategy(StrEnum):
    """Mechanism used to maintain sticky proxy sessions."""

    SESSION_ID = "session_id"
    PORT_RANGE = "port_range"
    NUMERIC_SESSION_ID = "numeric_session_id"


@attrs.define(frozen=True, slots=True)
class ParamRuleConfig:
    """Configuration rule for a single parameter.

    Attributes:
        style: Optional parameter style ('kv', 'value_only', or 'key_only'). Defaults to None
            (inherits auth_format.default_style during pool resolution).
        converters: Tuple of registered converter function names executed in sequence.
        key: Optional override for parameter name in key-value formatting.
        kv_separator: Optional parameter-specific key-value separator override.
        allowed_countries: Tuple of allowed country codes if restricted.
        allowed_values: Tuple of allowed parameter values if restricted.
        default: Optional fallback default value when parameter is omitted.
        min_lifetime: Optional minimum session lifetime for lifetime parameter.
        max_lifetime: Optional maximum session lifetime for lifetime parameter.
        requires: Optional tuple of parameter names or context tokens required when this parameter is active.
        incompatible_with: Optional tuple of parameter names or context tokens incompatible with this parameter.
    """

    style: ParamStyle | None = None
    converters: tuple[str, ...] | None = None
    key: str | None = None
    kv_separator: str | None = None
    allowed_countries: tuple[str, ...] | None = None
    allowed_values: tuple[str, ...] | None = None
    default: str | None = None
    min_lifetime: timedelta | None = None
    max_lifetime: timedelta | None = None
    requires: tuple[str, ...] | None = None
    incompatible_with: tuple[str, ...] | None = None


@attrs.define(frozen=True, slots=True)
class IpLockConfig:
    """Configuration for locked/strict sticky IP session.

    Attributes:
        session_key: Alternative session parameter key (e.g. 'sessid_oneip').
        iplock_flag: Whether to activate iplock_flag parameter token when ip_lock is True.
    """

    session_key: str | None = None
    iplock_flag: bool = False

    def __attrs_post_init__(self) -> None:
        if not self.session_key and not self.iplock_flag:
            raise ConfigurationError(
                "IpLockConfig must specify either 'session_key' or 'iplock_flag: true'."
            )
        if self.session_key and self.iplock_flag:
            raise ConfigurationError(
                "IpLockConfig cannot specify both 'session_key' and 'iplock_flag: true'."
            )


@attrs.define(frozen=True, slots=True)
class StickyConfig:
    """Configuration for sticky session handling.

    Attributes:
        strategy: Sticky mechanism (session_id, port_range, numeric_session_id).
        param_name: Parameter key for session token when strategy is session_id.
        id_length: Character length of generated session token.
        min_port: Lower bound of port range when strategy is port_range.
        max_port: Upper bound of port range when strategy is port_range.
        min_session_id: Lower bound of numeric session ID when strategy is numeric_session_id.
        max_session_id: Upper bound of numeric session ID when strategy is numeric_session_id.
        ip_lock: Optional strict IP lock session configuration.
    """

    strategy: StickyStrategy = StickyStrategy.SESSION_ID
    param_name: str = "session"
    id_length: int = 8
    min_port: int | None = None
    max_port: int | None = None
    min_session_id: int | None = None
    max_session_id: int | None = None
    ip_lock: IpLockConfig | None = None
    explicit_fields: frozenset[str] = attrs.field(
        factory=frozenset, repr=False, eq=False, hash=False
    )


@attrs.define(frozen=True, slots=True)
class RotationConfig:
    """Configuration for IP rotation modes (rotating vs sticky).

    Attributes:
        rotation_flag: Whether to activate rotation_flag parameter token when is_sticky=False,
            or None to inherit from an ancestor config.
        sticky: Sticky session settings when is_sticky=True.
    """

    rotation_flag: bool | None = None
    sticky: StickyConfig | None = None


@attrs.define(frozen=True, slots=True)
class AuthFormatConfig:
    """Formatting rules for proxy credentials.

    Attributes:
        target: Whether parameters are appended to username or password.
        separator: Separator between parameter tokens.
        base_separator: Optional separator between base credential token and parameter tokens.
        default_style: Default parameter style if not overridden in params.
        kv_separator: Separator between key and value in kv format.
        param_order: Ordered tuple of parameter keys.
        main_params: Mapping of core parameter name to specific rule configuration.
        extra_params: Mapping of extra provider parameter name to specific rule configuration.
    """

    target: AuthTarget | None = None
    separator: str | None = None
    base_separator: str | None = None
    default_style: ParamStyle | None = None
    kv_separator: str | None = None
    param_order: tuple[str, ...] = ()
    main_params: dict[str, ParamRuleConfig] = attrs.field(factory=dict)
    extra_params: dict[str, ParamRuleConfig] = attrs.field(factory=dict)

    @property
    def all_params(self) -> dict[str, ParamRuleConfig]:
        """Combined mapping of main and extra parameter rules."""
        return {**self.extra_params, **self.main_params}


@attrs.define(frozen=True, slots=True)
class PoolConfig:
    """Configuration for a specific proxy pool.

    Attributes:
        extends: Optional parent pool type to inherit configuration from.
        hosts: Protocol-specific gateway host mapping, or 'default' host.
        ports: Protocol to port mapping, or 'default' port.
        auth_format: Credential formatting rules.
        rotation: IP rotation and sticky rules.
        supported_main_params: Tuple of supported main parameter names.
        supported_extra_params: Tuple of supported extra parameter names.
    """

    extends: ProxyPoolType | None = None
    hosts: dict[str, str] = attrs.field(factory=dict)
    ports: dict[str, int] = attrs.field(factory=dict)
    auth_format: AuthFormatConfig | None = None
    rotation: RotationConfig | None = None
    supported_main_params: tuple[str, ...] | None = None
    supported_extra_params: tuple[str, ...] | None = None

    @property
    def supported_params(self) -> tuple[str, ...]:
        """Return combined tuple of supported parameters."""
        return (self.supported_main_params or ()) + (self.supported_extra_params or ())


@attrs.define(frozen=True, slots=True)
class PoolCapabilities:
    """Read-only capabilities and constraints exposed by a resolved proxy pool.

    Attributes:
        params: Combined frozenset of supported main and extra parameter names.
        main_params: Frozenset of supported core cross-provider parameter names.
        extra_params: Frozenset of supported provider-specific extra parameter names.
        protocols: Tuple of connection protocols supported by the provider.
        pools: Tuple of proxy pool types supported by the provider.
        sticky_strategy: Sticky session mechanism used by the pool, or None if rotating-only.
        supports_sticky: Whether sticky sessions are configured for the pool.
        supports_ip_lock: Whether strict sticky IP lock is supported by the pool.
        supports_lifetime: Whether custom sticky session lifetimes are supported.
        min_lifetime: Minimum allowed sticky session lifetime, or None if unbounded/unsupported.
        max_lifetime: Maximum allowed sticky session lifetime, or None if unbounded/unsupported.
        sticky_range_bounds: Configured (min, max) bounds for port_range or numeric_session_id,
            or None if not applicable or unset.
    """

    params: frozenset[str]
    main_params: frozenset[str]
    extra_params: frozenset[str]
    protocols: tuple[ProxyServerProtocol, ...]
    pools: tuple[ProxyPoolType, ...]
    sticky_strategy: StickyStrategy | None
    supports_sticky: bool
    supports_ip_lock: bool
    supports_lifetime: bool = False
    min_lifetime: timedelta | None = None
    max_lifetime: timedelta | None = None
    sticky_range_bounds: tuple[int, int] | None = None


@attrs.define(frozen=True, slots=True)
class ResolvedPoolConfig:
    """Fully merged and validated configuration for a specific pool.

    Attributes:
        hosts: Effective mapping of protocol or 'default' to gateway host.
        ports: Effective mapping of protocol or 'default' to port.
        auth_format: Effective credential formatting rules.
        rotation: Effective rotation and sticky configuration.
        supported_main_params: Set of supported main parameter names.
        supported_extra_params: Set of supported extra parameter names.
    """

    ports: dict[str, int]
    auth_format: AuthFormatConfig
    rotation: RotationConfig
    supported_main_params: frozenset[str]
    supported_extra_params: frozenset[str]
    hosts: dict[str, str] = attrs.field(factory=dict)

    @property
    def supported_params(self) -> frozenset[str]:
        """Return combined set of supported parameters."""
        return self.supported_main_params | self.supported_extra_params


@attrs.define(frozen=True, slots=True, weakref_slot=True)
class ProviderConfig:
    """Full configuration specification for a proxy provider.

    Attributes:
        name: Name of the proxy provider (ProxyProviderName for built-ins, str for custom).
        supported_protocols: Protocols supported by the provider.
        common: Base configuration shared across pools.
        pools: Mapping of pool types to pool-specific configurations.
    """

    name: ProxyProviderName | str
    supported_protocols: tuple[ProxyServerProtocol, ...]
    common: PoolConfig
    pools: dict[ProxyPoolType, PoolConfig] = attrs.field(factory=dict)


@attrs.define(frozen=True, slots=True)
class BuildRequest:
    """Parameters required to build a proxy connection.

    Attributes:
        pool_type: Proxy pool type (residential, mobile, datacenter, isp).
        username: Base proxy account username.
        password: Base proxy account password.
        protocol: Connection protocol (HTTP, HTTPS, SOCKS5).
        is_sticky: Whether to create a sticky session.
        lifetime: Optional session lifetime as timedelta.
        continent: Optional continent targeting.
        country: Optional country targeting.
        state: Optional state/region targeting.
        city: Optional city targeting.
        zip_code: Optional postal/ZIP code.
        asn: Optional Autonomous System Number.
        os: Optional operating system specification.
        ip_version: Optional IP protocol version (4 or 6).
        extra_params: Optional provider-specific extra parameters and flags.
        host_override: Optional custom host override.
        port_override: Optional custom rotating gateway port override.
        sticky_range: Optional tuple of (min, max) for sticky sessions (numeric IDs or ports).
        is_strict: Whether strict mode is enabled.
        is_ip_lock: Whether strict IP lock session is requested.
        remote_dns: Whether remote DNS resolution is enabled (SOCKS5).
    """

    pool_type: ProxyPoolType
    username: str | None
    password: str | None
    protocol: ProxyServerProtocol
    is_sticky: bool
    lifetime: timedelta | None = None
    continent: Continent | None = None
    country: Country | None = None
    state: Subdivision | None = None
    city: str | None = None
    zip_code: str | None = None
    asn: int | None = None
    os: OSType | None = None
    ip_version: IPVersion | None = None
    extra_params: dict[str, Any] = attrs.field(factory=dict)
    host_override: str | None = None
    port_override: int | None = None
    sticky_range: tuple[int, int] | None = None
    is_strict: bool = True
    is_ip_lock: bool = False
    remote_dns: bool = False


_EMPTY_MAPPING: Mapping[str, Any] = MappingProxyType({})


def _to_readonly_mapping(value: Mapping[str, Any]) -> Mapping[str, Any]:
    """Wrap a mapping in an immutable MappingProxyType view."""
    return (
        value if isinstance(value, MappingProxyType) else MappingProxyType(dict(value))
    )


@attrs.frozen(kw_only=True, slots=True, eq=False)
class GeneratedProxy(ProxyServer):
    """Generated proxy connection with resolved targeting and session metadata.

    Extends ``proxy_string.ProxyServer`` with the effective parameters that were
    actually applied during proxy construction (after provider/pool filtering,
    ``strict=False`` fallback handling, and YAML default injection).

    Equality and hashing consider only the underlying connection attributes
    inherited from ``ProxyServer`` (``host``, ``port``, ``protocol``,
    ``username``, ``password``, ``remote_dns``).

    Attributes:
        provider_name: Target proxy provider name.
        proxy_pool: Target proxy pool type.
        base_username: Original base proxy account username passed to the provider, if any.
        base_password: Original base proxy account password passed to the provider, if any.
        sticky: Whether sticky session mode is active.
        ip_lock: Whether strict exit-IP lock is active.
        lifetime: Effective sticky session lifetime, if applied.
        session_id: Generated session identifier for token-based sticky sessions,
            or ``None`` for rotating and port-range sessions.
        continent: Applied continent targeting, if any.
        country: Applied country targeting, if any.
        state: Applied state/subdivision targeting, if any.
        city: Applied city targeting, if any.
        zip_code: Applied postal/ZIP code targeting, if any.
        asn: Applied Autonomous System Number, if any.
        os: Applied operating system targeting, if any.
        ip_version: Applied IP version targeting, if any.
        extra_params: Read-only mapping of applied provider-specific extra parameters.
    """

    provider_name: ProxyProviderName | str = attrs.field(eq=False, hash=False)
    proxy_pool: ProxyPoolType = attrs.field(eq=False, hash=False)
    base_username: str | None = attrs.field(default=None, eq=False, hash=False)
    base_password: str | None = attrs.field(
        default=None,
        eq=False,
        hash=False,
        repr=lambda v: "'***'" if v is not None else "None",
    )
    sticky: bool = attrs.field(default=False, eq=False, hash=False)
    ip_lock: bool = attrs.field(default=False, eq=False, hash=False)
    lifetime: timedelta | None = attrs.field(default=None, eq=False, hash=False)
    session_id: str | None = attrs.field(default=None, eq=False, hash=False)
    continent: Continent | None = attrs.field(default=None, eq=False, hash=False)
    country: Country | None = attrs.field(default=None, eq=False, hash=False)
    state: Subdivision | None = attrs.field(default=None, eq=False, hash=False)
    city: str | None = attrs.field(default=None, eq=False, hash=False)
    zip_code: str | None = attrs.field(default=None, eq=False, hash=False)
    asn: int | None = attrs.field(default=None, eq=False, hash=False)
    os: OSType | None = attrs.field(default=None, eq=False, hash=False)
    ip_version: IPVersion | None = attrs.field(default=None, eq=False, hash=False)
    extra_params: Mapping[str, Any] = attrs.field(
        default=_EMPTY_MAPPING,
        converter=_to_readonly_mapping,
        eq=False,
        hash=False,
    )

    def __eq__(self, other: object) -> bool:
        """Compare proxy connections by network and credential attributes only."""
        if not isinstance(other, ProxyServer):
            return NotImplemented
        return (
            self.host,
            self.port,
            self.protocol,
            self.username,
            self.password,
            self.remote_dns,
        ) == (
            other.host,
            other.port,
            other.protocol,
            other.username,
            other.password,
            other.remote_dns,
        )

    def __hash__(self) -> int:
        """Compute hash consistent with ProxyServer connection attributes."""
        return super().__hash__()
