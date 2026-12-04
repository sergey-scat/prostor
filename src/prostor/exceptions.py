"""Domain exceptions and warnings for proxy string builder."""


class ProxyBuilderError(Exception):
    """Base exception for all errors in the prostor package."""


class ValidationError(ProxyBuilderError):
    """Raised when a parameter fails format validation or geographic lookup."""


class ConfigurationError(ProxyBuilderError):
    """Raised when provider configuration is invalid or missing."""


class UnsupportedPoolError(ProxyBuilderError):
    """Raised when the requested proxy pool is not supported by the provider."""


class UnsupportedParameterError(ProxyBuilderError):
    """Raised when an essential parameter or protocol is not supported."""


class UnsupportedParameterWarning(UserWarning):
    """Warning emitted when an optional parameter is not supported and ignored."""


class PoolExhaustedError(ProxyBuilderError):
    """Raised when a proxy pool has no available proxies left to return."""
