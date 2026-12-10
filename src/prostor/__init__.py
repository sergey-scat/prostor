"""Proxy string builder package for rotating proxy providers."""

from proxy_string import (
    ProxyServer,
    ProxyServerProtocol,
    ProxyStringFormat,
)

from prostor.config import clear_config_cache
from prostor.converters import (
    get_converter,
    register_converter,
    unregister_converter,
)
from prostor.enums import (
    Continent,
    IPVersion,
    OSType,
    ProxyPoolType,
    ProxyProviderName,
    RotationStrategy,
)
from prostor.exceptions import (
    ConfigurationError,
    PoolExhaustedError,
    ProxyBuilderError,
    UnsupportedParameterError,
    UnsupportedParameterWarning,
    UnsupportedPoolError,
    ValidationError,
)
from prostor.models import GeneratedProxy, PoolCapabilities
from prostor.pool import StaticProxyPool
from prostor.provider import RotatingProxyProvider
from prostor.types import (
    ConfigPathInput,
    ContinentInput,
    CountryInput,
    IPVersionInput,
    LifetimeInput,
    OSInput,
    ProtocolInput,
    ProviderNameInput,
    ProxyPoolInput,
    ProxyPoolProtocol,
    ProxyProviderProtocol,
    RotatingProtocolInput,
    RotationStrategyInput,
    StateInput,
    StickyRangeInput,
)

__all__ = [
    "ConfigPathInput",
    "ConfigurationError",
    "Continent",
    "ContinentInput",
    "CountryInput",
    "GeneratedProxy",
    "IPVersion",
    "IPVersionInput",
    "LifetimeInput",
    "OSInput",
    "OSType",
    "PoolCapabilities",
    "PoolExhaustedError",
    "ProtocolInput",
    "ProviderNameInput",
    "ProxyBuilderError",
    "ProxyPoolInput",
    "ProxyPoolProtocol",
    "ProxyPoolType",
    "ProxyProviderName",
    "ProxyProviderProtocol",
    "ProxyServer",
    "ProxyServerProtocol",
    "ProxyStringFormat",
    "RotatingProtocolInput",
    "RotatingProxyProvider",
    "RotationStrategy",
    "RotationStrategyInput",
    "StateInput",
    "StaticProxyPool",
    "StickyRangeInput",
    "UnsupportedParameterError",
    "UnsupportedParameterWarning",
    "UnsupportedPoolError",
    "ValidationError",
    "clear_config_cache",
    "get_converter",
    "register_converter",
    "unregister_converter",
]
__version__ = "1.1.1"
