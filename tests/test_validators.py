"""Unit tests for parameter validators and type normalizers."""

from datetime import timedelta

import pycountry
import pytest
from prostor.enums import Continent, IPVersion, OSType
from prostor.exceptions import ConfigurationError, ValidationError
from prostor.models import StickyConfig, StickyStrategy
from prostor.validators import (
    validate_asn,
    validate_bool,
    validate_city,
    validate_continent,
    validate_country,
    validate_ip_version,
    validate_lifetime,
    validate_os,
    validate_protocol,
    validate_state,
    validate_sticky_range,
    validate_zip_code,
)
from pycountry import SubdivisionHierarchy as Subdivision
from pycountry.db import Country


@pytest.mark.parametrize(
    ("input_val", "expected_alpha2"),
    [
        ("US", "US"),
        ("us", "US"),
        ("USA", "US"),
        ("United States", "US"),
        ("de", "DE"),
        ("DEU", "DE"),
        ("Germany", "DE"),
        ("GB", "GB"),
        ("United Kingdom", "GB"),
    ],
)
def test_validate_country_valid_strings_returns_country_object(
    input_val: str, expected_alpha2: str
) -> None:
    """Test valid country strings (name, alpha-2, alpha-3) normalize to Country."""
    result = validate_country(input_val)
    assert isinstance(result, Country)
    assert result.alpha_2 == expected_alpha2


def test_validate_country_country_object_passthrough() -> None:
    """Test already instantiated Country object passes through unchanged."""
    c = pycountry.countries.lookup("US")
    assert validate_country(c) is c


def test_validate_country_none_returns_none() -> None:
    """Test None input returns None."""
    assert validate_country(None) is None


@pytest.mark.parametrize(
    "invalid_input",
    [
        "NonExistentCountryXYZ",
        "ZZ",
        "ZZZ",
        "",
        "   ",
        123,
        True,
        False,
        ["US"],
    ],
)
def test_validate_country_invalid_inputs_raises_value_error(
    invalid_input: object,
) -> None:
    """Test invalid country inputs raise ValidationError."""
    with pytest.raises(ValidationError, match=r"Country|Unknown country"):
        validate_country(invalid_input)


@pytest.mark.parametrize(
    ("input_val", "expected"),
    [
        (60, timedelta(minutes=60)),
        (1, timedelta(minutes=1)),
        (120, timedelta(minutes=120)),
        ("60", timedelta(minutes=60)),
        ("120", timedelta(minutes=120)),
        (" 45 ", timedelta(minutes=45)),
        ("30s", timedelta(seconds=30)),
        ("10m", timedelta(minutes=10)),
        ("2h", timedelta(hours=2)),
        ("3d", timedelta(days=3)),
        ("1w", timedelta(weeks=1)),
        (timedelta(seconds=45), timedelta(seconds=45)),
        (timedelta(hours=5), timedelta(hours=5)),
    ],
)
def test_validate_lifetime_valid_inputs_returns_timedelta(
    input_val: object, expected: timedelta
) -> None:
    """Test valid lifetime integers, duration strings, and timedeltas convert to timedelta."""
    assert validate_lifetime(input_val) == expected


def test_validate_lifetime_none_returns_none() -> None:
    """Test None input returns None."""
    assert validate_lifetime(None) is None


@pytest.mark.parametrize(
    "invalid_input",
    [
        0,
        -1,
        -60,
        "0",
        "-5",
        "0s",
        "0m",
        "-10m",
        "abc",
        "60.5",
        "1h30m",
        True,
        False,
        3.14,
        [],
        timedelta(seconds=0),
        timedelta(seconds=-10),
    ],
)
def test_validate_lifetime_invalid_inputs_raises_value_error(
    invalid_input: object,
) -> None:
    """Test invalid lifetime inputs raise ValidationError."""
    with pytest.raises(ValidationError, match=r"Lifetime|lifetime"):
        validate_lifetime(invalid_input)


@pytest.mark.parametrize(
    ("input_val", "expected"),
    [
        (12345, 12345),
        (1, 1),
        ("12345", 12345),
        ("AS12345", 12345),
        ("as12345", 12345),
        ("  AS999  ", 999),
    ],
)
def test_validate_asn_valid_inputs_returns_int(
    input_val: object, expected: int
) -> None:
    """Test valid ASN inputs in numeric or ASxxxx format convert to int."""
    assert validate_asn(input_val) == expected


def test_validate_asn_none_returns_none() -> None:
    """Test None input returns None."""
    assert validate_asn(None) is None


@pytest.mark.parametrize(
    "invalid_input",
    [
        0,
        -1,
        -12345,
        "0",
        "AS0",
        "-12345",
        "AS-5",
        "ASabc",
        "abc",
        "",
        True,
        False,
        3.14,
        [],
    ],
)
def test_validate_asn_invalid_inputs_raises_value_error(
    invalid_input: object,
) -> None:
    """Test invalid ASN inputs raise ValidationError."""
    with pytest.raises(ValidationError, match=r"ASN|asn"):
        validate_asn(invalid_input)


@pytest.mark.parametrize(
    ("input_val", "expected"),
    [
        (OSType.WINDOWS, OSType.WINDOWS),
        (OSType.MACOS, OSType.MACOS),
        ("windows", OSType.WINDOWS),
        ("Windows", OSType.WINDOWS),
        ("WINDOWS", OSType.WINDOWS),
        ("macos", OSType.MACOS),
        ("MacOS", OSType.MACOS),
        ("linux", OSType.LINUX),
        ("android", OSType.ANDROID),
        ("ios", OSType.IOS),
        ("iOS", OSType.IOS),
    ],
)
def test_validate_os_valid_inputs_returns_ostype(
    input_val: object, expected: OSType
) -> None:
    """Test valid OS enum and case-insensitive strings convert to OSType."""
    assert validate_os(input_val) == expected


def test_validate_os_none_returns_none() -> None:
    """Test None input returns None."""
    assert validate_os(None) is None


@pytest.mark.parametrize(
    "invalid_input",
    [
        "solaris",
        "dos",
        "symbian",
        "",
        123,
        True,
        [],
    ],
)
def test_validate_os_invalid_inputs_raises_value_error(
    invalid_input: object,
) -> None:
    """Test invalid OS inputs raise ValidationError."""
    with pytest.raises(ValidationError, match=r"operating system|OS"):
        validate_os(invalid_input)


# --- validate_state tests ---


@pytest.mark.parametrize(
    ("country_code", "input_val", "expected_code"),
    [
        ("US", "NY", "US-NY"),
        ("US", "ny", "US-NY"),
        ("US", "US-NY", "US-NY"),
        ("US", "us-ny", "US-NY"),
        ("US", "New York", "US-NY"),
        ("US", "new york", "US-NY"),
        ("US", "California", "US-CA"),
        ("US", "CA", "US-CA"),
        ("GB", "ENG", "GB-ENG"),
        ("GB", "England", "GB-ENG"),
        ("DE", "Bayern", "DE-BY"),
        ("DE", "BY", "DE-BY"),
    ],
)
def test_validate_state_valid_inputs_returns_subdivision(
    country_code: str, input_val: str, expected_code: str
) -> None:
    """Test valid subdivision codes and names resolve to Subdivision object."""
    country = pycountry.countries.lookup(country_code)
    result = validate_state(input_val, country)
    assert isinstance(result, Subdivision)
    assert result.code == expected_code


def test_validate_state_subdivision_object_passthrough() -> None:
    """Test already instantiated Subdivision object passes through."""
    country = pycountry.countries.lookup("US")
    subdiv = pycountry.subdivisions.get(code="US-CA")
    assert validate_state(subdiv, country) is subdiv


def test_validate_state_subdivision_wrong_country_raises_value_error() -> None:
    """Test passing Subdivision from a different country raises ValidationError."""
    country_de = pycountry.countries.lookup("DE")
    subdiv_us = pycountry.subdivisions.get(code="US-NY")
    with pytest.raises(ValidationError, match=r"does not belong to country"):
        validate_state(subdiv_us, country_de)


def test_validate_state_none_returns_none() -> None:
    """Test None input returns None regardless of country."""
    country = pycountry.countries.lookup("US")
    assert validate_state(None, country) is None
    assert validate_state(None, None) is None


def test_validate_state_without_country_raises_value_error() -> None:
    """Test passing state with country=None raises ValidationError."""
    with pytest.raises(
        ValidationError, match=r"State requires country to be specified"
    ):
        validate_state("NY", None)


@pytest.mark.parametrize(
    "invalid_input",
    [
        "NonExistentStateXYZ",
        "ZZ",
        "",
        "   ",
        123,
        True,
        False,
        ["NY"],
    ],
)
def test_validate_state_invalid_inputs_raises_value_error(
    invalid_input: object,
) -> None:
    """Test invalid state inputs raise ValidationError."""
    country = pycountry.countries.lookup("US")
    with pytest.raises(
        ValidationError, match=r"Unknown subdivision|State must be|State cannot"
    ):
        validate_state(invalid_input, country)


# --- validate_city tests ---


@pytest.mark.parametrize(
    ("input_val", "expected"),
    [
        ("New York", "New York"),
        ("  London  ", "London"),
        ("Tokyo", "Tokyo"),
        ("Los Angeles", "Los Angeles"),
    ],
)
def test_validate_city_valid_strings_returns_clean_string(
    input_val: str, expected: str
) -> None:
    """Test valid city strings are stripped and returned."""
    country = pycountry.countries.lookup("US")
    assert validate_city(input_val, country) == expected


def test_validate_city_none_returns_none() -> None:
    """Test None city returns None regardless of country."""
    country = pycountry.countries.lookup("US")
    assert validate_city(None, country) is None
    assert validate_city(None, None) is None


def test_validate_city_without_country_raises_value_error() -> None:
    """Test passing city with country=None raises ValidationError."""
    with pytest.raises(ValidationError, match=r"City requires country to be specified"):
        validate_city("New York", None)


@pytest.mark.parametrize(
    "invalid_input",
    [
        "",
        "   ",
        123,
        True,
        False,
        [],
        {"city": "NY"},
    ],
)
def test_validate_city_invalid_inputs_raises_value_error(
    invalid_input: object,
) -> None:
    """Test invalid city inputs raise ValidationError."""
    country = pycountry.countries.lookup("US")
    with pytest.raises(ValidationError, match=r"City must be|City cannot be empty"):
        validate_city(invalid_input, country)


# --- validate_zip_code tests ---


@pytest.mark.parametrize(
    ("input_val", "expected"),
    [
        (10001, "10001"),
        (90210, "90210"),
        ("10001", "10001"),
        ("  90210  ", "90210"),
        ("SW1A 1AA", "SW1A 1AA"),
        ("K1A-0B1", "K1A-0B1"),
    ],
)
def test_validate_zip_code_valid_inputs_returns_string(
    input_val: object, expected: str
) -> None:
    """Test valid zip_code int and string inputs normalize to clean string."""
    country = pycountry.countries.lookup("US")
    assert validate_zip_code(input_val, country) == expected


def test_validate_zip_code_none_returns_none() -> None:
    """Test None zip_code returns None regardless of country."""
    country = pycountry.countries.lookup("US")
    assert validate_zip_code(None, country) is None
    assert validate_zip_code(None, None) is None


def test_validate_zip_code_without_country_raises_value_error() -> None:
    """Test passing zip_code with country=None raises ValidationError."""
    with pytest.raises(
        ValidationError, match=r"Zip code requires country to be specified"
    ):
        validate_zip_code("10001", None)


@pytest.mark.parametrize(
    "invalid_input",
    [
        0,
        -1,
        -10001,
        True,
        False,
        "",
        "   ",
        3.14,
        [],
    ],
)
def test_validate_zip_code_invalid_inputs_raises_value_error(
    invalid_input: object,
) -> None:
    """Test invalid zip_code inputs raise ValidationError."""
    country = pycountry.countries.lookup("US")
    with pytest.raises(
        ValidationError,
        match=r"Zip code cannot be a boolean|Zip code must be greater than 0|Zip code cannot be empty|Zip code must be",
    ):
        validate_zip_code(invalid_input, country)


# --- validate_sticky_range tests ---


@pytest.mark.parametrize(
    ("input_val", "expected"),
    [
        (None, None),
        (1, (1, 1)),
        (25, (1, 25)),
        ((1, 10), (1, 10)),
        ((5, 50), (5, 50)),
        ([1, 100], (1, 100)),
        ((10, 10), (10, 10)),
    ],
)
def test_validate_sticky_range_valid_inputs_returns_tuple(
    input_val: object, expected: tuple[int, int] | None
) -> None:
    """Test valid sticky_range inputs normalize to tuple of integers or None."""
    assert validate_sticky_range(input_val) == expected


@pytest.mark.parametrize(
    "invalid_input",
    [
        0,
        -5,
        True,
        False,
        "25",
        (10, 5),
        (0, 10),
        (-5, 10),
        (1,),
        (1, 2, 3),
        (True, 10),
        (1, False),
        ("1", "10"),
        3.14,
        {},
    ],
)
def test_validate_sticky_range_invalid_inputs_raises_value_error(
    invalid_input: object,
) -> None:
    """Test invalid sticky_range inputs raise ValidationError."""
    with pytest.raises(ValidationError, match=r"sticky_range"):
        validate_sticky_range(invalid_input)


@pytest.mark.parametrize(
    ("input_val", "sticky_cfg", "expected"),
    [
        (
            8500,
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=8001, max_port=63000
            ),
            (8001, 8500),
        ),
        (
            8001,
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=8001, max_port=63000
            ),
            (8001, 8001),
        ),
        (
            (8001, 8500),
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=8001, max_port=63000
            ),
            (8001, 8500),
        ),
        (
            (1, 65535),
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=None, max_port=None
            ),
            (1, 65535),
        ),
        (
            15000,
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=10000, max_port=None
            ),
            (10000, 15000),
        ),
    ],
)
def test_validate_sticky_range_port_range_valid_inputs_returns_tuple(
    input_val: object, sticky_cfg: StickyConfig, expected: tuple[int, int]
) -> None:
    """Test valid sticky_range inputs for PORT_RANGE normalize within configured bounds."""
    assert validate_sticky_range(input_val, sticky_config=sticky_cfg) == expected


@pytest.mark.parametrize(
    ("invalid_input", "sticky_cfg"),
    [
        (
            0,
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=8001, max_port=63000
            ),
        ),
        (
            65536,
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=8001, max_port=63000
            ),
        ),
        (
            8000,
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=8001, max_port=63000
            ),
        ),
        (
            63001,
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=8001, max_port=63000
            ),
        ),
        (
            (8000, 8500),
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=8001, max_port=63000
            ),
        ),
        (
            (8001, 63001),
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=8001, max_port=63000
            ),
        ),
        (
            (8001, 70000),
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=None, max_port=None
            ),
        ),
        (
            "8500",
            StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=8001, max_port=63000
            ),
        ),
    ],
)
def test_validate_sticky_range_port_range_invalid_inputs_raises_validation_error(
    invalid_input: object, sticky_cfg: StickyConfig
) -> None:
    """Test out-of-range or malformed sticky_range for PORT_RANGE raises ValidationError."""
    with pytest.raises(ValidationError, match=r"sticky_range"):
        validate_sticky_range(invalid_input, sticky_config=sticky_cfg)


def test_validate_sticky_range_port_range_config_errors() -> None:
    """Test PORT_RANGE raises ConfigurationError when min_port is missing for int or config is inverted."""
    with pytest.raises(ConfigurationError, match="min_port"):
        validate_sticky_range(
            8500,
            sticky_config=StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=None, max_port=63000
            ),
        )

    with pytest.raises(ConfigurationError, match="Invalid configured port range"):
        validate_sticky_range(
            (10000, 15000),
            sticky_config=StickyConfig(
                strategy=StickyStrategy.PORT_RANGE, min_port=25000, max_port=19999
            ),
        )


@pytest.mark.parametrize(
    ("input_val", "expected"),
    [
        (Continent.AF, Continent.AF),
        (Continent.AFRICA, Continent.AF),
        ("af", Continent.AF),
        ("AF", Continent.AF),
        ("aFrIcA", Continent.AF),
        ("an", Continent.AN),
        ("Antarctica", Continent.AN),
        ("as", Continent.AS),
        ("ASIA", Continent.AS),
        ("eu", Continent.EU),
        ("Europe", Continent.EU),
        ("na", Continent.NA),
        ("North America", Continent.NA),
        ("  north_america  ", Continent.NA),
        ("north-america", Continent.NA),
        ("oc", Continent.OC),
        ("Oceania", Continent.OC),
        ("sa", Continent.SA),
        ("South America", Continent.SA),
    ],
)
def test_validate_continent_valid_inputs_return_enum(
    input_val: object, expected: Continent
) -> None:
    """Test valid continent codes, names, and enums normalize to Continent."""
    assert validate_continent(input_val) == expected


def test_validate_continent_none_returns_none() -> None:
    """Test None continent input returns None."""
    assert validate_continent(None) is None


@pytest.mark.parametrize(
    "invalid_input",
    [
        "",
        "   ",
        "xx",
        "Atlantis",
        "middle east",
        123,
        True,
        ["eu"],
    ],
)
def test_validate_continent_invalid_inputs_raise_validation_error(
    invalid_input: object,
) -> None:
    """Test invalid continent inputs raise ValidationError."""
    with pytest.raises(ValidationError, match=r"Continent|Unknown continent"):
        validate_continent(invalid_input)


@pytest.mark.parametrize(
    ("input_val", "expected"),
    [
        (IPVersion.IPV4, IPVersion.IPV4),
        (IPVersion.IPV6, IPVersion.IPV6),
        (4, IPVersion.IPV4),
        (6, IPVersion.IPV6),
        ("4", IPVersion.IPV4),
        ("6", IPVersion.IPV6),
        (" 4 ", IPVersion.IPV4),
        ("ipv4", IPVersion.IPV4),
        ("IPv4", IPVersion.IPV4),
        ("ipv6", IPVersion.IPV6),
        ("IPV6", IPVersion.IPV6),
    ],
)
def test_validate_ip_version_valid_inputs_return_enum(
    input_val: object, expected: IPVersion
) -> None:
    """Test valid IP version integers, strings, and enums normalize to IPVersion."""
    assert validate_ip_version(input_val) == expected


def test_validate_ip_version_none_returns_none() -> None:
    """Test None IP version input returns None."""
    assert validate_ip_version(None) is None


@pytest.mark.parametrize(
    "invalid_input",
    [
        True,
        False,
        0,
        5,
        -4,
        4.0,
        "",
        "v4",
        "ipv5",
        ["4"],
    ],
)
def test_validate_ip_version_invalid_inputs_raise_validation_error(
    invalid_input: object,
) -> None:
    """Test invalid IP version inputs raise ValidationError."""
    with pytest.raises(ValidationError, match=r"IP version"):
        validate_ip_version(invalid_input)


@pytest.mark.parametrize("bad_protocol", [None, 123, True, "ftp"])
def test_validate_protocol_invalid_inputs_raise_validation_error(
    bad_protocol: object,
) -> None:
    """Test validate_protocol rejects non-string and unknown protocol values."""
    with pytest.raises(ValidationError, match="Invalid protocol"):
        validate_protocol(bad_protocol)


@pytest.mark.parametrize("bad_bool", [None, 1, "true"])
def test_validate_bool_non_bool_raises_validation_error(bad_bool: object) -> None:
    """Test validate_bool rejects non-boolean values."""
    with pytest.raises(ValidationError, match="strict must be a bool"):
        validate_bool(bad_bool, field_name="strict")
