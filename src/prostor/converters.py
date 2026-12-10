"""Pure value converter functions and atomic steps for parameter transformation."""

import math
import re
import threading
import unicodedata
from collections.abc import Callable, Mapping
from typing import Any, cast, overload

from prostor.exceptions import ConfigurationError

__all__ = [
    "get_converter",
    "register_converter",
    "unregister_converter",
]

_NON_LETTERS_UNDERSCORE_RE = re.compile(r"[^a-zA-Z_]+")
_MULTI_UNDERSCORE_RE = re.compile(r"_+")

# ---------------------------------------------------------------------------
# Atomic Attribute Extractors (Strict Mode)
# ---------------------------------------------------------------------------


def extract_attr_alpha_2(value: Any) -> str:
    """Extract 'alpha_2' attribute from value.

    Args:
        value: Object with alpha_2 attribute (e.g. Country).

    Returns:
        String value of alpha_2 attribute.

    Raises:
        AttributeError: If value has no alpha_2 attribute.
    """
    return str(value.alpha_2)


def extract_attr_alpha_3(value: Any) -> str:
    """Extract 'alpha_3' attribute from value.

    Args:
        value: Object with alpha_3 attribute (e.g. Country).

    Returns:
        String value of alpha_3 attribute.

    Raises:
        AttributeError: If value has no alpha_3 attribute.
    """
    return str(value.alpha_3)


def extract_attr_name(value: Any) -> str:
    """Extract 'name' attribute from value.

    Args:
        value: Object with name attribute (e.g. Country or Subdivision).

    Returns:
        String value of name attribute.

    Raises:
        AttributeError: If value has no name attribute.
    """
    return str(value.name)


def extract_attr_code(value: Any) -> str:
    """Extract 'code' attribute from value.

    Args:
        value: Object with code attribute (e.g. Subdivision).

    Returns:
        String value of code attribute.

    Raises:
        AttributeError: If value has no code attribute.
    """
    return str(value.code)


def extract_subdivision_short_code(value: Any) -> str:
    """Extract short subdivision code (part after hyphen) from value.

    Args:
        value: Object with code attribute (e.g. Subdivision with code 'US-NY').

    Returns:
        Short subdivision code (e.g. 'NY').

    Raises:
        AttributeError: If value has no code attribute.
    """
    return str(value.code).split("-")[-1]


# ---------------------------------------------------------------------------
# Atomic Text Transformers
# ---------------------------------------------------------------------------


def transform_lowercase(value: Any) -> str:
    """Convert input value to lowercased string.

    Args:
        value: Input value.

    Returns:
        Lowercased string representation.
    """
    return str(value).lower()


def transform_uppercase(value: Any) -> str:
    """Convert input value to uppercased string.

    Args:
        value: Input value.

    Returns:
        Uppercased string representation.
    """
    return str(value).upper()


def transform_underscore(value: Any) -> str:
    """Convert input string replacing spaces and hyphens with underscores.

    Args:
        value: Input value.

    Returns:
        Cleaned string with underscores.
    """
    return str(value).strip().replace(" ", "_").replace("-", "_")


def transform_letters_underscore(value: Any) -> str:
    """Convert input string to contain only ASCII letters and underscores.

    Transliterates Unicode diacritics to ASCII via NFKD normalization,
    replaces spaces and hyphens with underscores, removes any remaining
    non-letter/non-underscore characters, collapses consecutive underscores,
    and strips leading or trailing underscores.

    Args:
        value: Input value.

    Returns:
        Cleaned string containing only ASCII letters and underscores.
    """
    ascii_value = (
        unicodedata.normalize("NFKD", str(value))
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    underscored = transform_underscore(ascii_value)
    letters_only = _NON_LETTERS_UNDERSCORE_RE.sub("", underscored)
    return _MULTI_UNDERSCORE_RE.sub("_", letters_only).strip("_")


def transform_compact(value: Any) -> str:
    """Convert input string to compact form removing spaces, underscores, and dashes.

    Args:
        value: Input value.

    Returns:
        Cleaned compact string.
    """
    return str(value).replace(" ", "").replace("_", "").replace("-", "")


def transform_add_us_prefix(value: Any) -> str:
    """Ensure string has 'us_' prefix.

    Args:
        value: Input value.

    Returns:
        String with 'us_' prefix.
    """
    s = str(value)
    return s if s.startswith("us_") else f"us_{s}"


def transform_add_as_prefix(value: Any) -> str:
    """Ensure string has 'AS' prefix.

    Args:
        value: Input ASN value (integer or string).

    Returns:
        String with 'AS' prefix.
    """
    s = str(value)
    return s if s.upper().startswith("AS") else f"AS{s}"


def transform_dot(value: Any) -> str:
    """Convert input string replacing spaces and hyphens with dots.

    Args:
        value: Input value.

    Returns:
        Cleaned string with dots.
    """
    return str(value).strip().replace(" ", ".").replace("_", ".").replace("-", ".")


def transform_hyphen(value: Any) -> str:
    """Convert input string replacing spaces and underscores with hyphens.

    Args:
        value: Input value.

    Returns:
        Cleaned string with hyphens.
    """
    return str(value).strip().replace(" ", "-").replace("_", "-")


def transform_titlecase(value: Any) -> str:
    """Convert input value to titlecased string.

    Args:
        value: Input value.

    Returns:
        Titlecased string representation.
    """
    return str(value).title()


_EVOMI_OS_MAP: dict[str, str] = {
    "windows": "windows",
    "macos": "apple",
    "ios": "apple",
    "apple": "apple",
    "linux": "unix",
    "android": "unix",
    "unix": "unix",
}
_CONTINENT_NAME_MAP: dict[str, str] = {
    "af": "Africa",
    "an": "Antarctica",
    "as": "Asia",
    "eu": "Europe",
    "na": "North America",
    "oc": "Oceania",
    "sa": "South America",
}
_IPROYAL_CONTINENT_MAP: dict[str, str] = {
    "af": "africa",
    "eu": "europe",
    "na": "northamerica",
    "sa": "southlatinamerica",
}
_IPROYAL_US_HOMONYMOUS_CITIES: frozenset[str] = frozenset(
    {
        "california",
        "delaware",
        "kansas",
        "newyork",
        "oklahoma",
        "oregon",
        "washington",
        "wyoming",
    }
)
_NODEMAVEN_IPV4_MAP: dict[str, str] = {
    "4": "true",
    "ipv4": "true",
}


def _map_enum_value(value: Any, mapping: dict[str, str], error_prefix: str) -> str:
    """Normalize an enum or string value and map it via a lookup table."""
    val_str = (
        str(value.value).strip().lower()
        if hasattr(value, "value")
        else str(value).strip().lower()
    )
    try:
        return mapping[val_str]
    except KeyError as err:
        raise ValueError(f"{error_prefix}: '{value}'") from err


def transform_os_to_evomi_device(value: Any) -> str:
    """Map operating system type to Evomi TCP fingerprint device type.

    Args:
        value: Operating system value (e.g. OSType enum or string).

    Returns:
        Device type string ('windows', 'apple', or 'unix').

    Raises:
        ValueError: If value is not a recognized operating system.
    """
    return _map_enum_value(
        value, _EVOMI_OS_MAP, "Unsupported OS for Evomi device filtering"
    )


def transform_continent_to_name(value: Any) -> str:
    """Map continent code to official full continent name.

    Args:
        value: Continent enum or 2-letter code string.

    Returns:
        Full English continent name (e.g. 'North America').

    Raises:
        ValueError: If value is not a recognized continent code.
    """
    return _map_enum_value(value, _CONTINENT_NAME_MAP, "Unknown continent")


def transform_continent_to_iproyal_region(value: Any) -> str:
    """Map continent code to IPRoyal region wire value.

    Args:
        value: Continent enum or 2-letter code string ('af', 'eu', 'na', 'sa').

    Returns:
        IPRoyal region string ('africa', 'europe', 'northamerica', or 'southlatinamerica').

    Raises:
        ValueError: If value is not supported for IPRoyal region targeting.
    """
    return _map_enum_value(
        value,
        _IPROYAL_CONTINENT_MAP,
        "Unsupported continent for IPRoyal region targeting",
    )


def transform_ip_version_to_nodemaven_ipv4(value: Any) -> str:
    """Map IP version 4 to NodeMaven ipv4 flag value ('true').

    Args:
        value: IPVersion enum, integer, or string representing IPv4.

    Returns:
        String 'true'.

    Raises:
        ValueError: If value does not represent IPv4.
    """
    return _map_enum_value(
        value,
        _NODEMAVEN_IPV4_MAP,
        "Unsupported IP version for NodeMaven ipv4 targeting",
    )


def _is_us_country(country: Any) -> bool:
    """Return True if country represents the United States ('US')."""
    if country is None:
        return False
    if hasattr(country, "alpha_2"):
        return str(country.alpha_2).strip().upper() == "US"
    return str(country).strip().upper() in ("US", "USA", "UNITED STATES")


def transform_iproyal_us_city_suffix(
    value: Any,
    context: Mapping[str, Any] | None = None,
) -> str:
    """Append 'City' suffix for IPRoyal US cities whose names match US states.

    IPRoyal requires a 'City' suffix for certain US cities whose names collide
    with state names (California, Delaware, Kansas, New York, Oklahoma, Oregon,
    Washington, Wyoming). When ``context`` indicates ``country`` is the United
    States and the compacted lowercase city name matches one of these 8 cities,
    ``' City'`` is appended. Values that already include ``'City'`` or belong
    to other countries are returned unchanged as a string.

    Args:
        value: City value to transform.
        context: Optional mapping of active proxy parameters (expects ``'country'``).

    Returns:
        City string with ``' City'`` suffix appended when applicable.
    """
    city_str = str(value)
    if context is None or not _is_us_country(context.get("country")):
        return city_str
    if transform_compact(city_str).lower() in _IPROYAL_US_HOMONYMOUS_CITIES:
        return f"{city_str} City"
    return city_str


# ---------------------------------------------------------------------------
# Numeric and Unit Formatters
# ---------------------------------------------------------------------------


def transform_raw(value: Any) -> str:
    """Convert value to string representation without modification.

    Args:
        value: Input value.

    Returns:
        String representation.
    """
    return str(value)


def transform_timedelta_to_hms(value: Any) -> str:
    """Format duration into optimal unit (h, m, or s) without precision loss.

    Args:
        value: datetime.timedelta instance.

    Returns:
        Formatted duration string (e.g. '24h', '1h', '30m', '45s').

    Raises:
        TypeError: If value does not have a total_seconds method.
    """
    if not hasattr(value, "total_seconds"):
        raise TypeError(f"Expected datetime.timedelta, got {type(value).__name__}")
    total_seconds = math.ceil(value.total_seconds())
    if total_seconds > 0 and total_seconds % 3600 == 0:
        return f"{total_seconds // 3600}h"
    if total_seconds > 0 and total_seconds % 60 == 0:
        return f"{total_seconds // 60}m"
    return f"{total_seconds}s"


def transform_timedelta_to_dhm(value: Any) -> str:
    """Format duration into optimal unit (d, h, or m) rounding sub-minute values up.

    Args:
        value: datetime.timedelta instance.

    Returns:
        Formatted duration string (e.g. '1d', '2h', '30m').

    Raises:
        TypeError: If value does not have a total_seconds method.
    """
    if not hasattr(value, "total_seconds"):
        raise TypeError(f"Expected datetime.timedelta, got {type(value).__name__}")
    total_minutes = math.ceil(value.total_seconds() / 60)
    if total_minutes > 0 and total_minutes % 1440 == 0:
        return f"{total_minutes // 1440}d"
    if total_minutes > 0 and total_minutes % 60 == 0:
        return f"{total_minutes // 60}h"
    return f"{total_minutes}m"


def transform_timedelta_to_minutes(value: Any) -> str:
    """Convert duration to integer minutes with ceiling rounding.

    Args:
        value: datetime.timedelta instance.

    Returns:
        Integer minutes as string (e.g. '60', '1').

    Raises:
        TypeError: If value does not have a total_seconds method.
    """
    if not hasattr(value, "total_seconds"):
        raise TypeError(f"Expected datetime.timedelta, got {type(value).__name__}")
    minutes = math.ceil(value.total_seconds() / 60)
    return str(minutes)


def transform_timedelta_to_seconds(value: Any) -> str:
    """Convert duration to integer seconds.

    Args:
        value: datetime.timedelta instance.

    Returns:
        Integer seconds as string (e.g. '3600', '300').

    Raises:
        TypeError: If value does not have a total_seconds method.
    """
    if not hasattr(value, "total_seconds"):
        raise TypeError(f"Expected datetime.timedelta, got {type(value).__name__}")
    return str(math.ceil(value.total_seconds()))


def transform_timedelta_to_composite_hms(value: Any) -> str:
    """Format duration into composite hours, minutes, and seconds string.

    Args:
        value: datetime.timedelta instance.

    Returns:
        Formatted duration string (e.g. '8m20s', '1h', '1h30m', '45s').

    Raises:
        TypeError: If value does not have a total_seconds method.
    """
    if not hasattr(value, "total_seconds"):
        raise TypeError(f"Expected datetime.timedelta, got {type(value).__name__}")
    total_seconds = math.ceil(value.total_seconds())
    if total_seconds <= 0:
        return "0s"
    hours = total_seconds // 3600
    remainder = total_seconds % 3600
    minutes = remainder // 60
    seconds = remainder % 60
    parts: list[str] = []
    if hours > 0:
        parts.append(f"{hours}h")
    if minutes > 0:
        parts.append(f"{minutes}m")
    if seconds > 0 or not parts:
        parts.append(f"{seconds}s")
    return "".join(parts)


# ---------------------------------------------------------------------------
# Registry and Lookup
# ---------------------------------------------------------------------------

_REGISTRY: dict[str, Callable[[Any], str]] = {
    # Atomic attribute extractors
    "get_attr_alpha_2": extract_attr_alpha_2,
    "get_attr_alpha_3": extract_attr_alpha_3,
    "get_attr_name": extract_attr_name,
    "get_attr_code": extract_attr_code,
    "get_subdivision_short_code": extract_subdivision_short_code,
    # Atomic text transformers
    "lowercase": transform_lowercase,
    "uppercase": transform_uppercase,
    "titlecase": transform_titlecase,
    "underscore": transform_underscore,
    "letters_underscore": transform_letters_underscore,
    "compact": transform_compact,
    "dot": transform_dot,
    "hyphen": transform_hyphen,
    "add_us_prefix": transform_add_us_prefix,
    "add_as_prefix": transform_add_as_prefix,
    "os_to_evomi_device": transform_os_to_evomi_device,
    "continent_to_name": transform_continent_to_name,
    "continent_to_iproyal_region": transform_continent_to_iproyal_region,
    "iproyal_us_city_suffix": transform_iproyal_us_city_suffix,
    "ip_version_to_nodemaven_ipv4": transform_ip_version_to_nodemaven_ipv4,
    # Atomic numbers and unit formatters
    "raw": transform_raw,
    "timedelta_to_dhm": transform_timedelta_to_dhm,
    "timedelta_to_hms": transform_timedelta_to_hms,
    "timedelta_to_minutes": transform_timedelta_to_minutes,
    "timedelta_to_seconds": transform_timedelta_to_seconds,
    "timedelta_to_composite_hms": transform_timedelta_to_composite_hms,
}


_REGISTRY_LOCK = threading.RLock()
_BUILTIN_CONVERTERS: frozenset[str] = frozenset(_REGISTRY)
_CONTEXT_CONVERTERS: frozenset[str] = frozenset({"iproyal_us_city_suffix"})


def get_converter(name: str) -> Callable[[Any], str]:
    """Retrieve converter function by registered name.

    Args:
        name: Name of the converter.

    Returns:
        Callable converter function.

    Raises:
        ConfigurationError: If converter name is not found in registry.
    """
    with _REGISTRY_LOCK:
        try:
            return _REGISTRY[name]
        except KeyError as err:
            raise ConfigurationError(f"Unknown parameter converter: '{name}'") from err


def apply_converter(
    name: str,
    value: Any,
    context: Mapping[str, Any] | None = None,
) -> str:
    """Retrieve and execute a registered converter with optional parameter context.

    Args:
        name: Registered converter name.
        value: Parameter value to transform.
        context: Optional read-only mapping of active parameters.

    Returns:
        Transformed string value.

    Raises:
        ConfigurationError: If converter name is not found in registry.
    """
    fn = get_converter(name)
    if name in _CONTEXT_CONVERTERS:
        return cast("Callable[[Any, Mapping[str, Any] | None], str]", fn)(
            value, context
        )
    return fn(value)


@overload
def register_converter(
    name: str,
    fn: Callable[[Any], str],
    *,
    overwrite: bool = False,
) -> Callable[[Any], str]: ...


@overload
def register_converter(
    name: str,
    fn: None = None,
    *,
    overwrite: bool = False,
) -> Callable[[Callable[[Any], str]], Callable[[Any], str]]: ...


def register_converter(
    name: str,
    fn: Callable[[Any], str] | None = None,
    *,
    overwrite: bool = False,
) -> Any:
    """Register a custom parameter converter function.

    Can be used as a function:
        register_converter("custom", my_func)

    Or as a decorator:
        @register_converter("custom")
        def my_func(value: Any) -> str:
            ...

    Args:
        name: Unique identifier for the converter referenced in YAML configs.
        fn: Converter callable accepting a parameter value and returning a string.
        overwrite: Whether to overwrite an existing converter with the same name. Defaults to False.

    Returns:
        The registered callable, or a decorator if fn was not supplied.

    Raises:
        ConfigurationError: If name is not a non-empty string, fn is not callable,
            or converter already exists and overwrite is False.
    """
    if not isinstance(name, str) or not name.strip():
        raise ConfigurationError("Converter name must be a non-empty string.")
    clean_name = name.strip()

    def decorator(func: Callable[[Any], str]) -> Callable[[Any], str]:
        if not callable(func):
            raise ConfigurationError(f"Converter '{clean_name}' must be a callable.")
        with _REGISTRY_LOCK:
            if clean_name in _REGISTRY and not overwrite:
                raise ConfigurationError(
                    f"Converter '{clean_name}' is already registered. Set overwrite=True to replace it."
                )
            _REGISTRY[clean_name] = func
        return func

    if fn is not None:
        return decorator(fn)
    return decorator


def unregister_converter(name: str) -> None:
    """Unregister a custom parameter converter function.

    Args:
        name: Name of the converter to remove from the registry.

    Raises:
        ConfigurationError: If converter is built-in or not found in the registry.
    """
    clean_name = name.strip()
    if clean_name in _BUILTIN_CONVERTERS:
        raise ConfigurationError(
            f"Built-in converter '{clean_name}' cannot be unregistered."
        )
    with _REGISTRY_LOCK:
        if clean_name not in _REGISTRY:
            raise ConfigurationError(f"Converter '{clean_name}' is not registered.")
        del _REGISTRY[clean_name]
