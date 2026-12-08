"""Type definitions and protocol contracts for proxy string builder."""

from collections.abc import Iterator, Mapping, Sequence
from datetime import timedelta
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from proxy_string import ProxyServer, ProxyServerProtocol
from pycountry import SubdivisionHierarchy as Subdivision
from pycountry.db import Country

from prostor.enums import (
    Continent,
    IPVersion,
    OSType,
    ProxyPoolType,
    ProxyProviderName,
    RotationStrategy,
)
from prostor.models import GeneratedProxy, PoolCapabilities

type ProviderNameInput = (
    ProxyProviderName
    | Literal[
        "byteful",
        "dataimpulse",
        "decodo",
        "evomi",
        "floppydata",
        "iproyal",
        "nodemaven",
        "oxylabs",
        "packetstream",
        "proxyseller",
        "soax",
        "webshare",
    ]
)

type ProxyPoolInput = (
    ProxyPoolType | Literal["residential", "mobile", "datacenter", "isp"]
)

# socks4 is supported by proxy-string and valid for StaticProxyPool,
# whereas rotating proxy provider gateways only support http, https, and socks5.
type ProtocolInput = ProxyServerProtocol | Literal["http", "https", "socks4", "socks5"]

type RotatingProtocolInput = ProxyServerProtocol | Literal["http", "https", "socks5"]

type OSInput = OSType | Literal["windows", "macos", "linux", "android", "ios"]

type ContinentInput = (
    Continent
    | Literal[
        "af",
        "an",
        "as",
        "eu",
        "na",
        "oc",
        "sa",
        "AF",
        "AN",
        "AS",
        "EU",
        "NA",
        "OC",
        "SA",
        "Africa",
        "Antarctica",
        "Asia",
        "Europe",
        "North America",
        "Oceania",
        "South America",
    ]
)

type IPVersionInput = IPVersion | Literal[4, 6, "4", "6", "ipv4", "ipv6"]

type StickyRangeInput = tuple[int, int] | Sequence[int] | int

type LifetimeInput = int | str | timedelta

type CountryInput = str | Country

type StateInput = str | Subdivision

type ConfigPathInput = Path | str

type RotationStrategyInput = RotationStrategy | Literal["round_robin", "random"]


@runtime_checkable
class ProxyPoolProtocol(Protocol):
    """Protocol defining the interface for static proxy pools."""

    @property
    def total_count(self) -> int:
        """Return the total number of unique proxies loaded into the pool."""
        ...

    @property
    def active_count(self) -> int:
        """Return the number of currently active proxies available in the pool."""
        ...

    @property
    def dead_count(self) -> int:
        """Return the number of proxies currently marked as dead."""
        ...

    @property
    def dead_proxies(self) -> tuple[ProxyServer, ...]:
        """Return a snapshot tuple of proxies currently marked as dead."""
        ...

    @property
    def strategy(self) -> RotationStrategy:
        """Return the configured rotation strategy."""
        ...

    @property
    def loop(self) -> bool:
        """Return whether rotation wraps around when reaching the end."""
        ...

    @property
    def consume(self) -> bool:
        """Return whether proxies are removed from the pool upon retrieval."""
        ...

    @property
    def is_exhausted(self) -> bool:
        """Return True if no proxies can currently be retrieved by get_proxy()."""
        ...

    def get_proxy(self) -> ProxyServer:
        """Get a proxy server from the pool according to the configured rotation strategy."""
        ...

    def mark_dead(self, proxy: ProxyServer) -> bool:
        """Mark a proxy as dead and remove it from active rotation."""
        ...

    def mark_alive(self, proxy: ProxyServer) -> bool:
        """Restore a single dead proxy back into active rotation."""
        ...

    def reset(self) -> None:
        """Restore all proxies back to active rotation and reset the rotation cursor."""
        ...

    def __len__(self) -> int:
        """Return the number of currently active proxies."""
        ...

    def __bool__(self) -> bool:
        """Return True if there are active proxies in the pool."""
        ...

    def __contains__(self, proxy: object) -> bool:
        """Check if a proxy is currently active in the pool."""
        ...

    def __iter__(self) -> Iterator[ProxyServer]:
        """Iterate over a snapshot copy of active proxies."""
        ...


@runtime_checkable
class ProxyProviderProtocol(Protocol):
    """Protocol defining the interface for rotating proxy providers."""

    @property
    def provider_name(self) -> ProxyProviderName | str:
        """Return target proxy provider name."""
        ...

    @property
    def proxy_pool(self) -> ProxyPoolType:
        """Return target proxy pool type."""
        ...

    @property
    def capabilities(self) -> PoolCapabilities:
        """Return capabilities and supported features of the resolved pool."""
        ...

    @property
    def protocol(self) -> ProxyServerProtocol:
        """Return default connection protocol when omitted in get_proxy()."""
        ...

    @property
    def lifetime(self) -> timedelta | None:
        """Return default sticky session lifetime when omitted in get_proxy()."""
        ...

    @property
    def extra_params(self) -> Mapping[str, Any]:
        """Return read-only mapping view of default extra parameters."""
        ...

    @property
    def strict(self) -> bool:
        """Return whether strict validation mode is enabled by default."""
        ...

    @property
    def is_custom_provider(self) -> bool:
        """Return whether the provider was loaded from a custom configuration file."""
        ...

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
    ) -> GeneratedProxy:
        """Generate proxy connection details with specified criteria."""
        ...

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
    ) -> GeneratedProxy:
        """Generate sticky proxy connection details."""
        ...
