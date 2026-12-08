"""Enumeration types for the proxy string builder package."""

from enum import IntEnum, StrEnum

from proxy_string import ProxyServerProtocol

__all__ = [
    "Continent",
    "IPVersion",
    "OSType",
    "ProxyPoolType",
    "ProxyProviderName",
    "ProxyServerProtocol",
    "RotationStrategy",
]


class ProxyPoolType(StrEnum):
    """Supported proxy pool types."""

    RESIDENTIAL = "residential"
    MOBILE = "mobile"
    DATACENTER = "datacenter"
    ISP = "isp"


class ProxyProviderName(StrEnum):
    """Supported proxy provider names."""

    BYTEFUL = "byteful"
    DATAIMPULSE = "dataimpulse"
    DECODO = "decodo"
    EVOMI = "evomi"
    FLOPPYDATA = "floppydata"
    IPROYAL = "iproyal"
    NODEMAVEN = "nodemaven"
    OXYLABS = "oxylabs"
    PACKETSTREAM = "packetstream"
    PROXYSELLER = "proxyseller"
    SOAX = "soax"
    WEBSHARE = "webshare"


class OSType(StrEnum):
    """Supported operating systems for fingerprint targeting."""

    WINDOWS = "windows"
    MACOS = "macos"
    LINUX = "linux"
    ANDROID = "android"
    IOS = "ios"


class Continent(StrEnum):
    """Supported continents for geographic proxy targeting."""

    AF = "af"
    AN = "an"
    AS = "as"
    EU = "eu"
    NA = "na"
    OC = "oc"
    SA = "sa"
    AFRICA = "af"
    ANTARCTICA = "an"
    ASIA = "as"
    EUROPE = "eu"
    NORTH_AMERICA = "na"
    OCEANIA = "oc"
    SOUTH_AMERICA = "sa"


class IPVersion(IntEnum):
    """Supported IP protocol versions for proxy exit nodes."""

    IPV4 = 4
    IPV6 = 6

    def __str__(self) -> str:
        """Return numeric IP version string ('4' or '6')."""
        return str(self.value)


class RotationStrategy(StrEnum):
    """Strategy for selecting proxies from a static pool."""

    ROUND_ROBIN = "round_robin"
    RANDOM = "random"
