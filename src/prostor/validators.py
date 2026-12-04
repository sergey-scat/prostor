"""Validators and type normalizers for proxy configuration parameters."""

import re
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import pycountry
import pycountry.db
from proxy_string import ProxyServerProtocol
from pycountry import SubdivisionHierarchy as Subdivision
from pycountry.db import Country

from prostor.enums import Continent, IPVersion, OSType
from prostor.exceptions import ConfigurationError, ValidationError
from prostor.models import StickyConfig, StickyStrategy

_LIFETIME_REGEX = re.compile(r"^(\d+)([smhdw])?$")


_CONTINENT_ALIASES: dict[str, Continent] = {
    "af": Continent.AF,
    "africa": Continent.AF,
    "an": Continent.AN,
    "antarctica": Continent.AN,
    "as": Continent.AS,
    "asia": Continent.AS,
    "eu": Continent.EU,
    "europe": Continent.EU,
    "na": Continent.NA,
    "north america": Continent.NA,
    "oc": Continent.OC,
    "oceania": Continent.OC,
    "sa": Continent.SA,
    "south america": Continent.SA,
}

_IP_VERSION_STR_MAP: dict[str, IPVersion] = {
    "4": IPVersion.IPV4,
    "ipv4": IPVersion.IPV4,
    "6": IPVersion.IPV6,
    "ipv6": IPVersion.IPV6,
}


def validate_continent(value: Any) -> Continent | None:
    """Validate and normalize continent input to a Continent enum.

    Args:
        value: Continent enum, 2-letter code, full continent name (case-insensitive),
            or None.

    Returns:
        Validated Continent enum instance, or None if input was None.

    Raises:
        ValidationError: If value is not a recognized continent code or name.
    """
    if value is None:
        return None

    if isinstance(value, Continent):
        return value

    if not isinstance(value, str):
        raise ValidationError(
            f"Continent must be a Continent enum or string, got {type(value).__name__}."
        )

    clean_val = " ".join(
        value.strip().lower().replace("_", " ").replace("-", " ").split()
    )
    if not clean_val:
        raise ValidationError("Continent cannot be empty.")

    try:
        return _CONTINENT_ALIASES[clean_val]
    except KeyError as err:
        raise ValidationError(f"Unknown continent: '{value}'.") from err


def validate_ip_version(value: Any) -> IPVersion | None:
    """Validate and normalize IP version input to an IPVersion enum.

    Args:
        value: IPVersion enum, integer (4 or 6), string ('4', '6', 'ipv4', 'ipv6'),
            or None.

    Returns:
        Validated IPVersion enum instance, or None if input was None.

    Raises:
        ValidationError: If value is a boolean, invalid type, or unsupported version.
    """
    if value is None:
        return None

    if isinstance(value, bool):
        raise ValidationError("IP version cannot be a boolean.")

    if isinstance(value, IPVersion):
        return value

    if isinstance(value, int):
        try:
            return IPVersion(value)
        except ValueError as err:
            raise ValidationError(
                f"Invalid IP version: {value}. Allowed values: 4, 6."
            ) from err

    if isinstance(value, str):
        clean_val = value.strip().lower()
        try:
            return _IP_VERSION_STR_MAP[clean_val]
        except KeyError as err:
            raise ValidationError(
                f"Invalid IP version: '{value}'. Allowed values: 4, 6."
            ) from err

    raise ValidationError(
        f"IP version must be an IPVersion enum, integer (4 or 6), or string, got {type(value).__name__}."
    )


def validate_country(value: Any) -> Country | None:
    """Validate and normalize country input to a pycountry Country object.

    Args:
        value: Country name, ISO 3166 alpha-2/alpha-3 code, Country object, or None.

    Returns:
        Validated pycountry Country instance, or None if input was None.

    Raises:
        ValidationError: If value is not a valid country name or code.
    """
    if value is None:
        return None

    if isinstance(value, Country):
        return value

    if not isinstance(value, str):
        raise ValidationError(
            f"Country must be a string or pycountry Country instance, got {type(value).__name__}."
        )

    clean_val = value.strip()
    if not clean_val:
        raise ValidationError("Country cannot be empty.")

    try:
        return pycountry.countries.lookup(clean_val)
    except LookupError as err:
        raise ValidationError(f"Unknown country: '{value}'.") from err


_LIFETIME_UNIT_KWARGS: dict[str, str] = {
    "s": "seconds",
    "m": "minutes",
    "h": "hours",
    "d": "days",
    "w": "weeks",
}


def _parse_lifetime_string(value: str) -> timedelta:
    """Parse a single-unit lifetime duration string into a datetime.timedelta."""
    clean_val = value.strip().lower()
    match = _LIFETIME_REGEX.match(clean_val)
    if not match:
        raise ValidationError(
            f"Lifetime must be a positive integer, timedelta, or duration string (e.g. '30s', '10m', '2h', '3d', '1w'), got '{value}'."
        )
    amount = int(match.group(1))
    if amount <= 0:
        raise ValidationError(f"Lifetime must be greater than 0, got {amount}.")
    unit = match.group(2) or "m"
    kwarg = _LIFETIME_UNIT_KWARGS[unit]
    return timedelta(**{kwarg: amount})


def validate_lifetime(value: Any) -> timedelta | None:
    """Validate and normalize lifetime input to a positive datetime.timedelta.

    Args:
        value: Integer (minutes), duration string (e.g. '30s', '10m', '2h', '3d', '1w', '60'),
            timedelta instance, or None.

    Returns:
        Positive datetime.timedelta instance, or None if input was None.

    Raises:
        ValidationError: If value is not a positive duration or valid duration format.
    """
    if value is None:
        return None

    if isinstance(value, bool):
        raise ValidationError("Lifetime cannot be a boolean.")

    if isinstance(value, timedelta):
        if value.total_seconds() <= 0:
            raise ValidationError(f"Lifetime must be greater than 0, got {value}.")
        return value

    if isinstance(value, int):
        if value <= 0:
            raise ValidationError(f"Lifetime must be greater than 0, got {value}.")
        return timedelta(minutes=value)

    if isinstance(value, str):
        return _parse_lifetime_string(value)

    raise ValidationError(
        f"Lifetime must be an integer, timedelta, or duration string, got {type(value).__name__}."
    )


def validate_asn(value: Any) -> int | None:
    """Validate and normalize Autonomous System Number (ASN) to a positive integer.

    Args:
        value: Positive integer, or string formatted as 'ASxxxx' or 'xxxx', or None.

    Returns:
        Positive integer ASN, or None if input was None.

    Raises:
        ValidationError: If value cannot be converted to a positive integer ASN.
    """
    if value is None:
        return None

    if isinstance(value, bool):
        raise ValidationError("ASN cannot be a boolean.")

    if isinstance(value, int):
        if value <= 0:
            raise ValidationError(f"ASN must be greater than 0, got {value}.")
        return value

    if isinstance(value, str):
        clean_val = value.strip()
        # Remove optional case-insensitive 'AS' prefix
        digits_only = re.sub(r"^(?i:as)", "", clean_val).strip()
        if digits_only.isdigit():
            int_val = int(digits_only)
            if int_val > 0:
                return int_val
        raise ValidationError(
            f"Invalid ASN format: '{value}'. Expected positive number or 'ASxxxx'."
        )

    raise ValidationError(
        f"ASN must be an integer or string, got {type(value).__name__}."
    )


def validate_os(value: Any) -> OSType | None:
    """Validate and normalize operating system specification to an OSType enum.

    Args:
        value: OSType enum instance, case-insensitive string, or None.

    Returns:
        OSType enum instance, or None if input was None.

    Raises:
        ValidationError: If value is not a recognized operating system.
    """
    if value is None:
        return None

    if isinstance(value, OSType):
        return value

    if isinstance(value, str):
        clean_val = value.strip().lower()
        try:
            return OSType(clean_val)
        except ValueError as err:
            allowed = ", ".join(repr(o.value) for o in OSType)
            raise ValidationError(
                f"Invalid operating system: '{value}'. Allowed values: {allowed}."
            ) from err

    raise ValidationError(
        f"OS must be an OSType enum or string, got {type(value).__name__}."
    )


def _find_subdivision(clean_val: str, country: Country) -> Subdivision | None:
    """Find subdivision by code or name within the specified country.

    Args:
        clean_val: Cleaned subdivision string.
        country: Target country instance.

    Returns:
        Matched Subdivision instance or None.
    """
    # 1. Try with country prefix (e.g. US-NY)
    code_with_country = f"{country.alpha_2}-{clean_val.upper()}"
    subdiv = pycountry.subdivisions.get(code=code_with_country)
    if subdiv is not None:
        return subdiv

    # 2. Try exact code as provided (e.g. US-NY passed directly)
    candidate = pycountry.subdivisions.get(code=clean_val.upper())
    if candidate is not None and candidate.country_code == country.alpha_2:
        return candidate

    # 3. Match against country subdivisions by name or short code
    country_subdivs = pycountry.subdivisions.get(country_code=country.alpha_2) or []
    target_lower = clean_val.lower()
    for s in country_subdivs:
        short_code = s.code.split("-")[-1].lower()
        if s.name.lower() == target_lower or short_code == target_lower:
            return s

    return None


def validate_state(value: Any, country: Country | None) -> Subdivision | None:
    """Validate and normalize state/subdivision input to a pycountry Subdivision.

    Args:
        value: Subdivision code, ISO 3166-2 code, name, Subdivision object, or None.
        country: Validated Country object corresponding to the state.

    Returns:
        Validated pycountry Subdivision instance, or None if input was None.

    Raises:
        ValidationError: If country is None when value is provided, if value is invalid,
            or if the subdivision does not belong to the specified country.
    """
    if value is None:
        return None

    if country is None:
        raise ValidationError("State requires country to be specified.")

    if isinstance(value, (Subdivision, pycountry.db.Subdivision)):
        if value.country_code != country.alpha_2:
            raise ValidationError(
                f"Subdivision '{value.name}' ({value.code}) does not belong to country '{country.name}' ({country.alpha_2})."
            )
        return value

    if not isinstance(value, str):
        raise ValidationError(
            f"State must be a string or Subdivision instance, got {type(value).__name__}."
        )

    clean_val = value.strip()
    if not clean_val:
        raise ValidationError("State cannot be empty.")

    subdiv = _find_subdivision(clean_val, country)
    if subdiv is None:
        raise ValidationError(
            f"Unknown subdivision '{value}' for country '{country.name}' ({country.alpha_2})."
        )

    return subdiv


def validate_city(value: Any, country: Country | None) -> str | None:
    """Validate and normalize city input to a clean non-empty string.

    Args:
        value: City name string or None.
        country: Validated Country object corresponding to the city.

    Returns:
        Cleaned non-empty city string, or None if input was None.

    Raises:
        ValidationError: If country is None when value is provided, if value is not a string,
            or if value is an empty/whitespace-only string.
    """
    if value is None:
        return None

    if country is None:
        raise ValidationError("City requires country to be specified.")

    if not isinstance(value, str):
        raise ValidationError(f"City must be a string, got {type(value).__name__}.")

    clean_val = value.strip()
    if not clean_val:
        raise ValidationError("City cannot be empty.")

    return clean_val


def validate_zip_code(value: Any, country: Country | None) -> str | None:
    """Validate and normalize zip_code input to a clean string.

    Args:
        value: Postal code as a string, positive integer, or None.
        country: Validated Country object corresponding to the postal code.

    Returns:
        Cleaned postal code string, or None if input was None.

    Raises:
        ValidationError: If country is None when value is provided, if value is a boolean,
            non-positive integer, empty string, or invalid type.
    """
    if value is None:
        return None

    if country is None:
        raise ValidationError("Zip code requires country to be specified.")

    if isinstance(value, bool):
        raise ValidationError("Zip code cannot be a boolean.")

    if isinstance(value, int):
        if value <= 0:
            raise ValidationError(f"Zip code must be greater than 0, got {value}.")
        return str(value)

    if isinstance(value, str):
        clean_val = value.strip()
        if not clean_val:
            raise ValidationError("Zip code cannot be empty.")
        return clean_val

    raise ValidationError(
        f"Zip code must be a string or positive integer, got {type(value).__name__}."
    )


_EXPECTED_RANGE_PAIR_LENGTH = 2


def _validate_range_pair(bounds: Sequence[Any]) -> tuple[int, int]:
    """Validate that bounds tuple/list consists of 2 positive integers (min, max)."""
    if len(bounds) != _EXPECTED_RANGE_PAIR_LENGTH:
        raise ValidationError(
            f"sticky_range tuple must have exactly 2 elements (min, max), got {len(bounds)}."
        )
    min_val, max_val = bounds
    if isinstance(min_val, bool) or isinstance(max_val, bool):
        raise ValidationError("sticky_range bounds cannot be boolean.")
    if not isinstance(min_val, int) or not isinstance(max_val, int):
        raise ValidationError(
            f"sticky_range bounds must be integers, got ({type(min_val).__name__}, {type(max_val).__name__})."
        )
    if min_val < 1:
        raise ValidationError(f"sticky_range lower bound must be >= 1, got {min_val}.")
    if min_val > max_val:
        raise ValidationError(
            f"sticky_range lower bound {min_val} cannot exceed upper bound {max_val}."
        )
    return (min_val, max_val)


def _validate_port_range_sticky(
    value: Any,
    sticky_config: StickyConfig,
) -> tuple[int, int]:
    """Validate and normalize sticky_range for PORT_RANGE sticky strategy."""
    if isinstance(value, int):
        if not _MIN_PORT <= value <= _MAX_PORT:
            raise ValidationError(
                f"sticky_range port must be between {_MIN_PORT} and {_MAX_PORT}, got {value}."
            )
        if sticky_config.min_port is None:
            raise ConfigurationError(
                "Cannot resolve single-integer 'sticky_range' because 'min_port' is not configured for this pool."
            )
        min_val, max_val = sticky_config.min_port, value
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        min_val, max_val = _validate_range_pair(value)
    else:
        raise ValidationError(
            f"sticky_range must be an integer or tuple of 2 integers, got {type(value).__name__}."
        )

    if max_val > _MAX_PORT:
        raise ValidationError(
            f"sticky_range upper bound must be <= {_MAX_PORT}, got {max_val}."
        )
    if min_val > max_val:
        raise ValidationError(
            f"sticky_range lower bound {min_val} cannot exceed upper bound {max_val}."
        )

    allowed_min = (
        sticky_config.min_port if sticky_config.min_port is not None else _MIN_PORT
    )
    allowed_max = (
        sticky_config.max_port if sticky_config.max_port is not None else _MAX_PORT
    )
    if allowed_min > allowed_max:
        raise ConfigurationError(
            f"Invalid configured port range [{allowed_min}, {allowed_max}]."
        )
    if min_val < allowed_min or max_val > allowed_max:
        raise ValidationError(
            f"sticky_range [{min_val}, {max_val}] is out of allowed port range [{allowed_min}, {allowed_max}]."
        )
    return (min_val, max_val)


def validate_sticky_range(
    value: Any,
    *,
    sticky_config: StickyConfig | None = None,
) -> tuple[int, int] | None:
    """Validate and normalize sticky range for numeric session IDs or sticky port ranges.

    Args:
        value: Positive integer N (interpreted as 1..N for numeric session IDs or
            min_port..N for port_range), or tuple/list of 2 positive integers (min, max)
            where min <= max, or None.
        sticky_config: Optional resolved StickyConfig used to apply strategy-specific
            constraints (such as 1..65535 and configured port bounds for PORT_RANGE).

    Returns:
        Validated tuple (min, max) of integers, or None if input was None.

    Raises:
        ValidationError: If value is a boolean, non-positive integer, invalid tuple,
            out of bounds, or if min > max.
        ConfigurationError: If PORT_RANGE receives a single integer without configured
            min_port, or if configured port bounds are invalid.
    """
    if value is None:
        return None

    if isinstance(value, bool):
        raise ValidationError("sticky_range cannot be a boolean.")

    if (
        sticky_config is not None
        and sticky_config.strategy == StickyStrategy.PORT_RANGE
    ):
        return _validate_port_range_sticky(value, sticky_config)

    if isinstance(value, int):
        if value < 1:
            raise ValidationError(
                f"sticky_range upper bound must be >= 1, got {value}."
            )
        return (1, value)

    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return _validate_range_pair(value)

    raise ValidationError(
        f"sticky_range must be an integer or tuple of 2 integers, got {type(value).__name__}."
    )


_MIN_PORT = 1
_MAX_PORT = 65535


def validate_port(value: Any) -> int | None:
    """Validate optional TCP port override.

    Args:
        value: Port number (1..65535) or None.

    Returns:
        Validated port integer, or None if input was None.

    Raises:
        ValidationError: If value is not an integer in range 1..65535.
    """
    if value is None:
        return None

    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(
            f"Port must be an integer between {_MIN_PORT} and {_MAX_PORT}, got {type(value).__name__}."
        )

    if not _MIN_PORT <= value <= _MAX_PORT:
        raise ValidationError(
            f"Port must be between {_MIN_PORT} and {_MAX_PORT}, got {value}."
        )

    return value


def validate_protocol(value: Any) -> ProxyServerProtocol:
    """Validate and normalize proxy connection protocol to ProxyServerProtocol.

    Args:
        value: ProxyServerProtocol enum or case-insensitive protocol string.

    Returns:
        Validated ProxyServerProtocol enum instance.

    Raises:
        ValidationError: If value is not a recognized proxy protocol.
    """
    if isinstance(value, ProxyServerProtocol):
        return value
    if not isinstance(value, str):
        raise ValidationError(f"Invalid protocol: '{value}'.")
    try:
        return ProxyServerProtocol(value.strip().lower())
    except ValueError as err:
        raise ValidationError(f"Invalid protocol: '{value}'.") from err


def validate_bool(value: Any, *, field_name: str) -> bool:
    """Validate that a flag argument is strictly a boolean.

    Args:
        value: Value to validate.
        field_name: Parameter name used in error message.

    Returns:
        Validated boolean value.

    Raises:
        ValidationError: If value is not a bool.
    """
    if not isinstance(value, bool):
        raise ValidationError(
            f"{field_name} must be a bool, got {type(value).__name__}."
        )
    return value
