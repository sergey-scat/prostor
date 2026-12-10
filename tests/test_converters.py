"""Tests for parameter converter functions."""

from datetime import timedelta

import pycountry
import pytest
from prostor.converters import (
    apply_converter,
    extract_attr_alpha_2,
    extract_attr_alpha_3,
    extract_attr_code,
    extract_attr_name,
    extract_subdivision_short_code,
    get_converter,
    register_converter,
    transform_add_as_prefix,
    transform_add_us_prefix,
    transform_compact,
    transform_continent_to_iproyal_region,
    transform_continent_to_name,
    transform_dot,
    transform_hyphen,
    transform_ip_version_to_nodemaven_ipv4,
    transform_iproyal_us_city_suffix,
    transform_letters_underscore,
    transform_lowercase,
    transform_os_to_evomi_device,
    transform_raw,
    transform_timedelta_to_composite_hms,
    transform_timedelta_to_dhm,
    transform_timedelta_to_hms,
    transform_timedelta_to_minutes,
    transform_timedelta_to_seconds,
    transform_titlecase,
    transform_underscore,
    transform_uppercase,
    unregister_converter,
)
from prostor.enums import Continent, IPVersion, OSType
from prostor.exceptions import ConfigurationError


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        ("US", "us"),
        ("United-States", "united-states"),
        ("New York", "new york"),
        (123, "123"),
    ],
)
def test_transform_lowercase_various_inputs_correct_result(
    input_value: object, expected: str
) -> None:
    """Test transform_lowercase converts inputs to lowercased string."""
    assert transform_lowercase(input_value) == expected


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        ("us", "US"),
        ("de", "DE"),
        ("united-states", "UNITED-STATES"),
        ("New York", "NEW YORK"),
        (123, "123"),
    ],
)
def test_transform_uppercase_various_inputs_correct_result(
    input_value: object, expected: str
) -> None:
    """Test transform_uppercase converts inputs to uppercased string."""
    assert transform_uppercase(input_value) == expected


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        ("new york", "New York"),
        ("new-york", "New-York"),
        ("los_angeles", "Los_Angeles"),
        ("PARIS", "Paris"),
        (123, "123"),
    ],
)
def test_transform_titlecase_various_inputs_correct_result(
    input_value: object, expected: str
) -> None:
    """Test transform_titlecase converts inputs to titlecased string."""
    assert transform_titlecase(input_value) == expected


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        ("New York", "New-York"),
        ("new_york", "new-york"),
        ("los angeles", "los-angeles"),
        ("  trimmed  ", "trimmed"),
        ("already-hyphen", "already-hyphen"),
    ],
)
def test_transform_hyphen_correct_result(input_value: str, expected: str) -> None:
    """Test transform_hyphen converts spaces and underscores to hyphens."""
    assert transform_hyphen(input_value) == expected


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        ("Los Angeles", "Los_Angeles"),
        ("New York", "New_York"),
        ("san-francisco", "san_francisco"),
        ("berlin", "berlin"),
        ("Rio de Janeiro", "Rio_de_Janeiro"),
        ("  trimmed  ", "trimmed"),
        ("already_underscore", "already_underscore"),
    ],
)
def test_transform_underscore_correct_result(input_value: str, expected: str) -> None:
    """Test transform_underscore converts spaces and hyphens to underscores."""
    assert transform_underscore(input_value) == expected


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        ("Los Angeles", "Los_Angeles"),
        ("St. Louis", "St_Louis"),
        ("Coeur d'Alene", "Coeur_dAlene"),
        ("Washington, D.C.", "Washington_DC"),
        ("san-francisco", "san_francisco"),
        ("New  York", "New_York"),
        ("  _City 123_  ", "City"),
        ("already_underscore", "already_underscore"),
        ("São Paulo", "Sao_Paulo"),
        ("Zürich", "Zurich"),
        ("Montréal", "Montreal"),
        ("12345", ""),
    ],
)
def test_transform_letters_underscore_correct_result(
    input_value: str, expected: str
) -> None:
    """Test transform_letters_underscore transliterates diacritics and keeps ASCII letters and underscores."""
    assert transform_letters_underscore(input_value) == expected


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        ("New York", "NewYork"),
        ("New_York", "NewYork"),
        ("new-york", "newyork"),
        ("NEW YORK", "NEWYORK"),
        ("San Francisco", "SanFrancisco"),
        ("100 01", "10001"),
        ("a_b-c", "abc"),
    ],
)
def test_transform_compact_correct_result(input_value: str, expected: str) -> None:
    """Test transform_compact strips spaces, underscores, and hyphens."""
    assert transform_compact(input_value) == expected


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        ("california", "us_california"),
        ("new_york", "us_new_york"),
        ("us_california", "us_california"),
        ("north_carolina", "us_north_carolina"),
    ],
)
def test_transform_add_us_prefix_correct_result(
    input_value: str, expected: str
) -> None:
    """Test transform_add_us_prefix prepends us_ if not present."""
    assert transform_add_us_prefix(input_value) == expected


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        (12322, "AS12322"),
        ("1221", "AS1221"),
        ("AS12322", "AS12322"),
        ("as12322", "as12322"),
    ],
)
def test_transform_add_as_prefix_correct_result(
    input_value: object, expected: str
) -> None:
    """Test transform_add_as_prefix prepends AS if not present."""
    assert transform_add_as_prefix(input_value) == expected


def test_transform_raw_returns_string_representation() -> None:
    """Test transform_raw leaves value as string."""
    assert transform_raw(12345) == "12345"
    assert transform_raw("custom_token") == "custom_token"


def test_extract_attr_alpha_2_success() -> None:
    """Test extract_attr_alpha_2 extracts alpha_2 code from Country."""
    country = pycountry.countries.get(alpha_2="US")
    assert country is not None
    assert extract_attr_alpha_2(country) == "US"


def test_extract_attr_alpha_2_missing_attribute_raises_attribute_error() -> None:
    """Test extract_attr_alpha_2 raises AttributeError when alpha_2 is missing."""
    with pytest.raises(AttributeError, match="has no attribute 'alpha_2'"):
        extract_attr_alpha_2("US")


def test_extract_attr_alpha_3_success() -> None:
    """Test extract_attr_alpha_3 extracts alpha_3 code from Country."""
    country = pycountry.countries.get(alpha_2="US")
    assert country is not None
    assert extract_attr_alpha_3(country) == "USA"


def test_extract_attr_alpha_3_missing_attribute_raises_attribute_error() -> None:
    """Test extract_attr_alpha_3 raises AttributeError when alpha_3 is missing."""
    with pytest.raises(AttributeError, match="has no attribute 'alpha_3'"):
        extract_attr_alpha_3("US")


def test_extract_attr_name_success() -> None:
    """Test extract_attr_name extracts name from Country and Subdivision."""
    country = pycountry.countries.get(alpha_2="US")
    assert country is not None
    assert extract_attr_name(country) == "United States"

    subdiv = pycountry.subdivisions.get(code="US-NY")
    assert subdiv is not None
    assert extract_attr_name(subdiv) == "New York"


def test_extract_attr_name_missing_attribute_raises_attribute_error() -> None:
    """Test extract_attr_name raises AttributeError when name is missing."""
    with pytest.raises(AttributeError, match="has no attribute 'name'"):
        extract_attr_name(123)


def test_extract_attr_code_success() -> None:
    """Test extract_attr_code extracts code from Subdivision."""
    subdiv = pycountry.subdivisions.get(code="US-NY")
    assert subdiv is not None
    assert extract_attr_code(subdiv) == "US-NY"


def test_extract_attr_code_missing_attribute_raises_attribute_error() -> None:
    """Test extract_attr_code raises AttributeError when code is missing."""
    with pytest.raises(AttributeError, match="has no attribute 'code'"):
        extract_attr_code("US-NY")


def test_extract_subdivision_short_code_success() -> None:
    """Test extract_subdivision_short_code extracts short code after hyphen."""
    subdiv = pycountry.subdivisions.get(code="US-NY")
    assert subdiv is not None
    assert extract_subdivision_short_code(subdiv) == "NY"


def test_extract_subdivision_short_code_missing_attribute_raises_attribute_error() -> (
    None
):
    """Test extract_subdivision_short_code raises AttributeError when code is missing."""
    with pytest.raises(AttributeError, match="has no attribute 'code'"):
        extract_subdivision_short_code("NY")


def test_pipeline_chaining_country_alpha2_lowercase() -> None:
    """Test pipeline chaining: get_attr_alpha_2 followed by lowercase."""
    country = pycountry.countries.get(alpha_2="US")
    assert country is not None
    val = extract_attr_alpha_2(country)
    val = transform_lowercase(val)
    assert val == "us"


def test_pipeline_chaining_country_alpha2_uppercase() -> None:
    """Test pipeline chaining: get_attr_alpha_2 followed by uppercase."""
    country = pycountry.countries.get(alpha_2="US")
    assert country is not None
    val = extract_attr_alpha_2(country)
    val = transform_uppercase(val)
    assert val == "US"


def test_pipeline_chaining_subdivision_oxylabs_state() -> None:
    """Test pipeline chaining for OxyLabs state formatting: get_attr_name -> underscore -> lowercase -> add_us_prefix."""
    subdiv = pycountry.subdivisions.get(code="US-CA")
    assert subdiv is not None
    pipeline = [
        get_converter("get_attr_name"),
        get_converter("underscore"),
        get_converter("lowercase"),
        get_converter("add_us_prefix"),
    ]
    val: object = subdiv
    for step in pipeline:
        val = step(val)
    assert val == "us_california"


def test_pipeline_chaining_subdivision_compact_lowercase() -> None:
    """Test pipeline chaining for compact subdivision: get_attr_name -> compact -> lowercase."""
    subdiv = pycountry.subdivisions.get(code="US-NY")
    assert subdiv is not None
    pipeline = [
        get_converter("get_attr_name"),
        get_converter("compact"),
        get_converter("lowercase"),
    ]
    val: object = subdiv
    for step in pipeline:
        val = step(val)
    assert val == "newyork"


def test_pipeline_chaining_subdivision_short_code_lowercase() -> None:
    """Test pipeline chaining for short code: get_subdivision_short_code -> lowercase."""
    subdiv = pycountry.subdivisions.get(code="US-NY")
    assert subdiv is not None
    pipeline = [
        get_converter("get_subdivision_short_code"),
        get_converter("lowercase"),
    ]
    val: object = subdiv
    for step in pipeline:
        val = step(val)
    assert val == "ny"


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        (timedelta(milliseconds=500), "1s"),
        (timedelta(seconds=30), "30s"),
        (timedelta(seconds=45), "45s"),
        (timedelta(seconds=90), "90s"),
        (timedelta(minutes=1), "1m"),
        (timedelta(minutes=10), "10m"),
        (timedelta(seconds=3660), "61m"),
        (timedelta(hours=2), "2h"),
        (timedelta(days=1), "24h"),
        (timedelta(days=7), "168h"),
    ],
)
def test_transform_timedelta_to_hms_various_timedeltas_returns_optimal_unit(
    input_value: timedelta, expected: str
) -> None:
    """Test transform_timedelta_to_hms formats timedeltas into optimal h/m/s without precision loss."""
    assert transform_timedelta_to_hms(input_value) == expected


def test_transform_timedelta_to_hms_invalid_type_raises_type_error() -> None:
    """Test transform_timedelta_to_hms raises TypeError when input lacks total_seconds."""
    with pytest.raises(TypeError, match=r"Expected datetime\.timedelta"):
        transform_timedelta_to_hms("60m")


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        (timedelta(seconds=0), "0m"),
        (timedelta(seconds=30), "1m"),
        (timedelta(seconds=90), "2m"),
        (timedelta(minutes=1), "1m"),
        (timedelta(minutes=30), "30m"),
        (timedelta(minutes=90), "90m"),
        (timedelta(hours=1), "1h"),
        (timedelta(hours=2), "2h"),
        (timedelta(hours=25), "25h"),
        (timedelta(days=1), "1d"),
        (timedelta(days=7), "7d"),
    ],
)
def test_transform_timedelta_to_dhm_various_timedeltas_returns_optimal_unit(
    input_value: timedelta, expected: str
) -> None:
    """Test transform_timedelta_to_dhm formats timedeltas into optimal d/h/m units."""
    assert transform_timedelta_to_dhm(input_value) == expected


def test_transform_timedelta_to_dhm_invalid_type_raises_type_error() -> None:
    """Test transform_timedelta_to_dhm raises TypeError when input lacks total_seconds."""
    with pytest.raises(TypeError, match=r"Expected datetime\.timedelta"):
        transform_timedelta_to_dhm("60m")


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        (timedelta(seconds=0), "0s"),
        (timedelta(milliseconds=500), "1s"),
        (timedelta(seconds=45), "45s"),
        (timedelta(seconds=60), "1m"),
        (timedelta(seconds=500), "8m20s"),
        (timedelta(minutes=60), "1h"),
        (timedelta(minutes=90), "1h30m"),
        (timedelta(seconds=3660), "1h1m"),
        (timedelta(seconds=3625), "1h25s"),
        (timedelta(days=1), "24h"),
    ],
)
def test_transform_timedelta_to_composite_hms_various_timedeltas_returns_composite_string(
    input_value: timedelta, expected: str
) -> None:
    """Test transform_timedelta_to_composite_hms formats timedeltas into composite hms."""
    assert transform_timedelta_to_composite_hms(input_value) == expected


def test_transform_timedelta_to_composite_hms_invalid_type_raises_type_error() -> None:
    """Test transform_timedelta_to_composite_hms raises TypeError when input lacks total_seconds."""
    with pytest.raises(TypeError, match=r"Expected datetime\.timedelta"):
        transform_timedelta_to_composite_hms("60m")


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        (timedelta(minutes=1), "1"),
        (timedelta(minutes=60), "60"),
        (timedelta(seconds=30), "1"),
        (timedelta(seconds=90), "2"),
        (timedelta(hours=2), "120"),
        (timedelta(days=1), "1440"),
    ],
)
def test_transform_timedelta_to_minutes_various_timedeltas_returns_ceiling_minutes(
    input_value: timedelta, expected: str
) -> None:
    """Test transform_timedelta_to_minutes converts timedeltas to ceiling integer minutes."""
    assert transform_timedelta_to_minutes(input_value) == expected


def test_transform_timedelta_to_minutes_invalid_type_raises_type_error() -> None:
    """Test transform_timedelta_to_minutes raises TypeError when input lacks total_seconds."""
    with pytest.raises(TypeError, match=r"Expected datetime\.timedelta"):
        transform_timedelta_to_minutes(120)


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        (timedelta(milliseconds=500), "1"),
        (timedelta(seconds=30), "30"),
        (timedelta(seconds=90), "90"),
        (timedelta(minutes=1), "60"),
        (timedelta(minutes=60), "3600"),
        (timedelta(hours=2), "7200"),
        (timedelta(days=1), "86400"),
    ],
)
def test_transform_timedelta_to_seconds_various_timedeltas_returns_total_seconds(
    input_value: timedelta, expected: str
) -> None:
    """Test transform_timedelta_to_seconds converts timedeltas to total seconds."""
    assert transform_timedelta_to_seconds(input_value) == expected


def test_transform_timedelta_to_seconds_invalid_type_raises_type_error() -> None:
    """Test transform_timedelta_to_seconds raises TypeError when input lacks total_seconds."""
    with pytest.raises(TypeError, match=r"Expected datetime\.timedelta"):
        transform_timedelta_to_seconds(3600)


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        ("New York", "New.York"),
        ("New_York", "New.York"),
        ("new-york", "new.york"),
        ("southern.cape", "southern.cape"),
        ("Southern Cape", "Southern.Cape"),
        ("  trimmed  ", "trimmed"),
        ("berlin", "berlin"),
    ],
)
def test_transform_dot_correct_result(input_value: str, expected: str) -> None:
    """Test transform_dot converts spaces, underscores, and hyphens to dots."""
    assert transform_dot(input_value) == expected


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        (OSType.WINDOWS, "windows"),
        ("windows", "windows"),
        ("WINDOWS", "windows"),
        (OSType.MACOS, "apple"),
        (OSType.IOS, "apple"),
        ("macos", "apple"),
        ("ios", "apple"),
        ("apple", "apple"),
        (OSType.LINUX, "unix"),
        (OSType.ANDROID, "unix"),
        ("linux", "unix"),
        ("android", "unix"),
        ("unix", "unix"),
    ],
)
def test_transform_os_to_evomi_device_valid_inputs_correct_result(
    input_value: object, expected: str
) -> None:
    """Test transform_os_to_evomi_device maps operating systems to Evomi device types."""
    assert transform_os_to_evomi_device(input_value) == expected


def test_transform_os_to_evomi_device_unsupported_value_raises_value_error() -> None:
    """Test transform_os_to_evomi_device raises ValueError on unrecognized OS."""
    with pytest.raises(ValueError, match="Unsupported OS for Evomi device filtering"):
        transform_os_to_evomi_device("solaris")


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        (Continent.AF, "Africa"),
        (Continent.AN, "Antarctica"),
        (Continent.AS, "Asia"),
        (Continent.EU, "Europe"),
        (Continent.NA, "North America"),
        (Continent.OC, "Oceania"),
        (Continent.SA, "South America"),
        ("na", "North America"),
    ],
)
def test_transform_continent_to_name_valid_inputs_correct_result(
    input_value: object, expected: str
) -> None:
    """Test transform_continent_to_name maps continent codes to official names."""
    assert transform_continent_to_name(input_value) == expected


def test_transform_continent_to_name_invalid_raises_value_error() -> None:
    """Test transform_continent_to_name raises ValueError on unknown continent."""
    with pytest.raises(ValueError, match="Unknown continent"):
        transform_continent_to_name("xx")


@pytest.mark.parametrize(
    ("input_value", "expected"),
    [
        (Continent.AF, "africa"),
        (Continent.EU, "europe"),
        (Continent.NA, "northamerica"),
        (Continent.SA, "southlatinamerica"),
        ("eu", "europe"),
    ],
)
def test_transform_continent_to_iproyal_region_valid_inputs_correct_result(
    input_value: object, expected: str
) -> None:
    """Test transform_continent_to_iproyal_region maps supported continents."""
    assert transform_continent_to_iproyal_region(input_value) == expected


@pytest.mark.parametrize("unsupported", [Continent.AN, Continent.AS, Continent.OC])
def test_transform_continent_to_iproyal_region_unsupported_raises_value_error(
    unsupported: Continent,
) -> None:
    """Test transform_continent_to_iproyal_region raises ValueError for unmapped continents."""
    with pytest.raises(
        ValueError, match="Unsupported continent for IPRoyal region targeting"
    ):
        transform_continent_to_iproyal_region(unsupported)


@pytest.mark.parametrize("input_value", [IPVersion.IPV4, 4, "4", "ipv4"])
def test_transform_ip_version_to_nodemaven_ipv4_valid_inputs_return_true(
    input_value: object,
) -> None:
    """Test transform_ip_version_to_nodemaven_ipv4 maps IPv4 inputs to 'true'."""
    assert transform_ip_version_to_nodemaven_ipv4(input_value) == "true"


def test_transform_ip_version_to_nodemaven_ipv4_unsupported_raises_value_error() -> (
    None
):
    """Test transform_ip_version_to_nodemaven_ipv4 raises ValueError for IPv6."""
    with pytest.raises(
        ValueError, match="Unsupported IP version for NodeMaven ipv4 targeting"
    ):
        transform_ip_version_to_nodemaven_ipv4(IPVersion.IPV6)


def test_ip_version_str_returns_numeric_value() -> None:
    """Test IPVersion.__str__ returns numeric version string for raw formatting."""
    assert str(IPVersion.IPV4) == "4"
    assert str(IPVersion.IPV6) == "6"


@pytest.mark.parametrize(
    "name",
    [
        "get_attr_alpha_2",
        "get_attr_alpha_3",
        "get_attr_name",
        "get_attr_code",
        "get_subdivision_short_code",
        "lowercase",
        "uppercase",
        "titlecase",
        "underscore",
        "letters_underscore",
        "compact",
        "dot",
        "hyphen",
        "add_us_prefix",
        "add_as_prefix",
        "os_to_evomi_device",
        "continent_to_name",
        "continent_to_iproyal_region",
        "iproyal_us_city_suffix",
        "ip_version_to_nodemaven_ipv4",
        "raw",
        "timedelta_to_dhm",
        "timedelta_to_hms",
        "timedelta_to_minutes",
        "timedelta_to_seconds",
        "timedelta_to_composite_hms",
    ],
)
def test_get_converter_registered_names_returns_callable(name: str) -> None:
    """Test get_converter retrieves valid callables for known atomic names."""
    fn = get_converter(name)
    assert callable(fn)


@pytest.mark.parametrize(
    "legacy_name",
    [
        "convert_lowercase",
        "lowercase_compact",
        "lowercase_underscore",
        "country_alpha2",
        "country_alpha3",
        "country_name",
        "subdivision_code",
        "subdivision_code_full",
        "subdivision_name",
        "oxylabs_state",
        "suffix_m",
        "suffix_s",
        "seconds",
    ],
)
def test_get_converter_legacy_names_raise_configuration_error(legacy_name: str) -> None:
    """Test get_converter raises ConfigurationError for removed legacy converter names."""
    with pytest.raises(ConfigurationError, match="Unknown parameter converter"):
        get_converter(legacy_name)


def test_get_converter_unknown_name_raises_configuration_error() -> None:
    """Test get_converter raises ConfigurationError for unknown converter."""
    with pytest.raises(ConfigurationError, match="Unknown parameter converter"):
        get_converter("non_existent_converter")


def test_register_converter_direct_call_success() -> None:
    """Test register_converter registers callable via direct function invocation."""
    conv_name = "test_custom_prefix_direct"

    def my_conv(val: object) -> str:
        return f"prefixed_{val}"

    try:
        registered = register_converter(conv_name, my_conv)
        assert registered is my_conv
        fn = get_converter(conv_name)
        assert fn("hello") == "prefixed_hello"
    finally:
        unregister_converter(conv_name)


def test_register_converter_decorator_syntax_success() -> None:
    """Test register_converter registers callable via decorator syntax."""
    conv_name = "test_custom_decorator"

    try:

        @register_converter(conv_name)
        def my_decorated_conv(val: object) -> str:
            return f"decorated_{val}"

        fn = get_converter(conv_name)
        assert fn("world") == "decorated_world"
    finally:
        unregister_converter(conv_name)


@pytest.mark.parametrize("invalid_name", ["", "   ", None, 123])
def test_register_converter_invalid_name_raises_configuration_error(
    invalid_name: object,
) -> None:
    """Test register_converter raises ConfigurationError for empty or invalid names."""
    with pytest.raises(
        ConfigurationError, match="Converter name must be a non-empty string"
    ):
        register_converter(invalid_name, lambda x: str(x))  # type: ignore[arg-type]


def test_register_converter_non_callable_raises_configuration_error() -> None:
    """Test register_converter raises ConfigurationError when fn is not callable."""
    with pytest.raises(ConfigurationError, match="must be a callable"):
        register_converter("test_invalid_fn", "not_callable")  # type: ignore[arg-type]


def test_register_converter_duplicate_without_overwrite_raises_configuration_error() -> (
    None
):
    """Test register_converter raises ConfigurationError when registering duplicate without overwrite."""
    conv_name = "test_duplicate_no_overwrite"
    try:
        register_converter(conv_name, lambda x: f"v1_{x}")
        with pytest.raises(ConfigurationError, match="is already registered"):
            register_converter(conv_name, lambda x: f"v2_{x}")
    finally:
        unregister_converter(conv_name)


def test_register_converter_duplicate_with_overwrite_success() -> None:
    """Test register_converter replaces converter when overwrite=True."""
    conv_name = "test_duplicate_with_overwrite"
    try:
        register_converter(conv_name, lambda x: f"v1_{x}")
        register_converter(conv_name, lambda x: f"v2_{x}", overwrite=True)
        fn = get_converter(conv_name)
        assert fn("data") == "v2_data"
    finally:
        unregister_converter(conv_name)


def test_unregister_converter_existing_name_success() -> None:
    """Test unregister_converter removes converter from registry."""
    conv_name = "test_to_unregister"
    register_converter(conv_name, lambda x: str(x))
    assert get_converter(conv_name) is not None
    unregister_converter(conv_name)
    with pytest.raises(ConfigurationError):
        get_converter(conv_name)


def test_unregister_converter_unknown_name_raises_configuration_error() -> None:
    """Test unregister_converter raises ConfigurationError when converter is not registered."""
    with pytest.raises(ConfigurationError, match="is not registered"):
        unregister_converter("totally_unregistered_converter_name")


def test_unregister_converter_builtin_raises_configuration_error() -> None:
    """Test unregister_converter forbids removing built-in converters."""
    with pytest.raises(ConfigurationError, match="cannot be unregistered"):
        unregister_converter("raw")


def test_register_and_unregister_converter_strips_surrounding_whitespace() -> None:
    """Test register_converter and unregister_converter normalize surrounding whitespace."""
    try:
        register_converter("  padded_custom_conv  ", lambda x: f"ok:{x}")
        assert get_converter("padded_custom_conv")("val") == "ok:val"
    finally:
        unregister_converter("  padded_custom_conv  ")


@pytest.mark.parametrize(
    ("city", "country", "expected"),
    [
        ("California", pycountry.countries.get(alpha_2="US"), "California City"),
        ("Delaware", pycountry.countries.get(alpha_2="US"), "Delaware City"),
        ("Kansas", pycountry.countries.get(alpha_2="US"), "Kansas City"),
        ("New York", pycountry.countries.get(alpha_2="US"), "New York City"),
        ("Oklahoma", pycountry.countries.get(alpha_2="US"), "Oklahoma City"),
        ("Oregon", pycountry.countries.get(alpha_2="US"), "Oregon City"),
        ("Washington", pycountry.countries.get(alpha_2="US"), "Washington City"),
        ("Wyoming", pycountry.countries.get(alpha_2="US"), "Wyoming City"),
        ("new york", "US", "new york City"),
        ("new_york", "usa", "new_york City"),
        ("new-york", "United States", "new-york City"),
        ("New  York", "us", "New  York City"),
        ("newyork", "US", "newyork City"),
        ("New York City", "US", "New York City"),
        ("newyorkcity", "US", "newyorkcity"),
        ("new_york_city", "US", "new_york_city"),
        ("Los Angeles", "US", "Los Angeles"),
        ("Washington", pycountry.countries.get(alpha_2="GB"), "Washington"),
        ("New York", "CA", "New York"),
        ("Washington", None, "Washington"),
    ],
)
def test_transform_iproyal_us_city_suffix_various_inputs_correct_result(
    city: str,
    country: object,
    expected: str,
) -> None:
    """Test transform_iproyal_us_city_suffix appends 'City' only for matching US cities."""
    assert transform_iproyal_us_city_suffix(city, {"country": country}) == expected


def test_transform_iproyal_us_city_suffix_without_context_returns_unchanged() -> None:
    """Test transform_iproyal_us_city_suffix returns input unchanged when context is omitted or empty."""
    assert transform_iproyal_us_city_suffix("New York") == "New York"
    assert transform_iproyal_us_city_suffix("New York", {}) == "New York"


def test_apply_converter_handles_standard_and_context_converters() -> None:
    """Test apply_converter passes context to context-aware converters and ignores it for standard ones."""
    assert apply_converter("lowercase", "New York", {"country": "US"}) == "new york"
    assert (
        apply_converter("iproyal_us_city_suffix", "New York", {"country": "US"})
        == "New York City"
    )
    with pytest.raises(ConfigurationError, match="Unknown parameter converter"):
        apply_converter("unknown_conv", "value")
