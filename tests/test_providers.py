"""End-to-end provider tests verifying string generation against benchmark rules."""

import re
from datetime import timedelta
from pathlib import Path
from types import MappingProxyType

import pytest
from prostor import (
    ConfigurationError,
    Continent,
    IPVersion,
    OSType,
    PoolCapabilities,
    ProviderNameInput,
    ProxyPoolType,
    ProxyProviderName,
    ProxyProviderProtocol,
    ProxyServer,
    ProxyServerProtocol,
    RotatingProxyProvider,
    UnsupportedParameterError,
    UnsupportedParameterWarning,
    UnsupportedPoolError,
    ValidationError,
)
from prostor.config import clear_config_cache
from prostor.models import StickyStrategy


def test_iproyal_residential_sticky_matches_example() -> None:
    """Test IPRoyal residential sticky proxy formats correctly matching AGENTS.md example."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(
        sticky=True,
        lifetime=120,
        country="US",
        state="NY",
        city="New York",
    )

    url = str(proxy)
    assert url.startswith(
        "http://user1:passw1_country-us_state-newyork_city-newyorkcity_session-"
    )
    assert url.endswith("_lifetime-2h@geo.iproyal.com:12321")
    assert proxy.host == "geo.iproyal.com"
    assert proxy.port == 12321
    assert proxy.protocol == ProxyServerProtocol.HTTP


def test_iproyal_residential_rotating_without_session() -> None:
    """Test IPRoyal rotating proxy (sticky=False) produces credentials without session/lifetime."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(
        sticky=False,
        country="US",
    )

    assert str(proxy) == "http://user1:passw1_country-us@geo.iproyal.com:12321"


def test_iproyal_state_forbidden_for_non_us_raises_error() -> None:
    """Test IPRoyal raises UnsupportedParameterError when state is passed with non-US country."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'state' is only supported for countries: us",
    ):
        provider.get_proxy(country="DE", state="Bayern")


def test_dataimpulse_residential_sticky_full_parameters() -> None:
    """Test DataImpulse sticky residential proxy formats semicolons, dot kv, and compact strings."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(
        sticky=True,
        lifetime=45,
        country="US",
        state="New York",
        city="New York",
        asn=12345,
        zip_code="100 01",
    )

    url = str(proxy)
    # Compact format: "New York" -> "newyork", "100 01" -> "10001"
    assert (
        "user1__cr.us;state.newyork;city.newyork;zip.10001;asn.12345;sessid."
        in proxy.username
    )
    assert ";sessttl.45" in proxy.username
    # In WHATWG URL representation, semicolons in userinfo are percent-encoded
    assert (
        "user1__cr.us%3Bstate.newyork%3Bcity.newyork%3Bzip.10001%3Basn.12345%3Bsessid."
        in url
    )
    assert "%3Bsessttl.45:passw1@gw.dataimpulse.com:823" in url
    assert proxy.port == 823


@pytest.mark.parametrize(
    ("protocol_input", "expected_protocol", "expected_port"),
    [
        (ProxyServerProtocol.HTTP, ProxyServerProtocol.HTTP, 823),
        (ProxyServerProtocol.HTTPS, ProxyServerProtocol.HTTPS, 823),
        (ProxyServerProtocol.SOCKS5, ProxyServerProtocol.SOCKS5, 824),
        ("socks5", ProxyServerProtocol.SOCKS5, 824),
    ],
)
def test_dataimpulse_protocol_dependent_ports(
    protocol_input: ProxyServerProtocol | str,
    expected_protocol: ProxyServerProtocol,
    expected_port: int,
) -> None:
    """Test DataImpulse assigns port 823 for HTTP(S) and 824 for SOCKS5."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(protocol=protocol_input)
    assert proxy.protocol == expected_protocol
    assert proxy.port == expected_port


def test_dataimpulse_exclusion_extra_params_and_nocr_lowercase() -> None:
    """Test DataImpulse exclusion extra_params (nocr, nostate, nocity, nozip) formatting."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy_nocr = provider.get_proxy(extra_params={"nocr": "DE,FR"})
    assert proxy_nocr.username == "user1__nocr.de,fr"

    proxy = provider.get_proxy(
        country="US",
        extra_params={
            "nostate": "New York",
            "nocity": "Los Angeles",
            "nozip": "100 01",
        },
    )

    assert (
        proxy.username == "user1__cr.us;nostate.newyork;nocity.losangeles;nozip.10001"
    )


def test_dataimpulse_anon_allows_only_documented_value() -> None:
    """Test DataImpulse anon extra_param accepts '1' and rejects undocumented '0'."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(extra_params={"anon": "1"})
    assert proxy.username == "user1__anon.1"

    with pytest.raises(UnsupportedParameterError, match="Allowed values: 1"):
        provider.get_proxy(extra_params={"anon": "0"})


def test_webshare_residential_rotating_with_country() -> None:
    """Test Webshare rotating residential proxy formats with country and rotate token."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(
        sticky=False,
        country="US",
    )

    assert str(proxy) == "http://user1-us-rotate:passw1@p.webshare.io:80"


def test_webshare_residential_sticky_with_city_underscore_kv() -> None:
    """Test Webshare residential proxy formats city with underscore kv syntax."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="myuser",
        password="mypassword",
    )

    proxy = provider.get_proxy(
        sticky=True,
        country="US",
        city="Los Angeles",
    )

    url = str(proxy)
    assert url.startswith("http://myuser-us-city_los_angeles-")
    assert url.endswith(":mypassword@p.webshare.io:80")


@pytest.mark.parametrize(
    ("city", "expected_city"),
    [
        ("St. Louis", "st_louis"),
        ("Coeur d'Alene", "coeur_dalene"),
        ("Washington, D.C.", "washington_dc"),
        ("San-Francisco", "san_francisco"),
    ],
)
def test_webshare_residential_city_strips_non_letters_and_keeps_underscores(
    city: str, expected_city: str
) -> None:
    """Test Webshare city formatting keeps only ASCII letters and underscores."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="myuser",
        password="mypassword",
    )

    proxy = provider.get_proxy(country="US", city=city)

    assert (
        str(proxy)
        == f"http://myuser-us-city_{expected_city}-rotate:mypassword@p.webshare.io:80"
    )


def test_webshare_socks5_port_assignment() -> None:
    """Test Webshare assigns port 1080 for SOCKS5 protocol."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(protocol=ProxyServerProtocol.SOCKS5)
    assert proxy.protocol == ProxyServerProtocol.SOCKS5
    assert proxy.port == 1080


def test_webshare_residential_rotating_with_asn_returns_correct_url() -> None:
    """Test Webshare rotating residential proxy formats with asn and rotate token."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(
        protocol=ProxyServerProtocol.SOCKS5,
        sticky=False,
        asn=1,
    )

    assert str(proxy) == "socks5h://user1-asn_1-rotate:passw1@p.webshare.io:1080"


def test_webshare_residential_rotating_with_country_and_city_preserves_order() -> None:
    """Test Webshare residential proxy formats country and city in correct order."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(
        sticky=False,
        country="US",
        city="Los Angeles",
    )

    assert (
        str(proxy) == "http://user1-us-city_los_angeles-rotate:passw1@p.webshare.io:80"
    )


def test_webshare_residential_sticky_with_asn_generates_session_token() -> None:
    """Test Webshare residential proxy formats asn with sticky session id."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(
        sticky=True,
        asn=1,
    )

    url = str(proxy)
    assert url.startswith("http://user1-asn_1-")
    assert url.endswith(":passw1@p.webshare.io:80")


def test_webshare_datacenter_with_asn_emits_warning_and_ignores_parameter() -> None:
    """Test Webshare datacenter proxy warns when asn is passed and ignores it in lenient mode."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
        strict=False,
    )

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameter 'asn' is not supported by provider 'webshare' for pool 'datacenter'.",
    ):
        proxy = provider.get_proxy(asn=1)

    assert str(proxy) == "http://user1-rotate:passw1@p.webshare.io:80"


def test_webshare_residential_rotating_with_state_returns_correct_url() -> None:
    """Test Webshare rotating residential proxy formats state with underscore kv syntax."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(
        protocol=ProxyServerProtocol.SOCKS5,
        sticky=False,
        country="US",
        state="District of Columbia",
    )

    assert (
        str(proxy)
        == "socks5h://user1-us-state_district_of_columbia-rotate:passw1@p.webshare.io:1080"
    )


def test_webshare_residential_rotating_with_zip_code_returns_correct_url() -> None:
    """Test Webshare rotating residential proxy formats postalcode kv syntax."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(
        protocol=ProxyServerProtocol.SOCKS5,
        sticky=False,
        country="US",
        zip_code="12345",
    )

    assert (
        str(proxy)
        == "socks5h://user1-us-postalcode_12345-rotate:passw1@p.webshare.io:1080"
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"country": "US", "state": "California", "city": "Los Angeles"},
        {"country": "US", "state": "California", "zip_code": "90001"},
        {"country": "US", "city": "Los Angeles", "zip_code": "90001"},
        {"country": "US", "asn": 7922},
    ],
)
def test_webshare_residential_incompatible_parameters_raise_error(
    kwargs: dict[str, str | int],
) -> None:
    """Test Webshare residential proxy rejects mutually exclusive geo and asn parameters."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        provider.get_proxy(sticky=False, **kwargs)


def test_webshare_residential_non_us_country_with_state_or_zip_raises_unsupported_parameter_error() -> (
    None
):
    """Test Webshare residential proxy raises UnsupportedParameterError if state or zip used without US."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'zip_code' is only supported for countries: us",
    ):
        provider.get_proxy(country="DE", zip_code="10115")


def test_webshare_datacenter_with_state_and_zip_emits_warning_and_ignores() -> None:
    """Test Webshare datacenter proxy warns when state and zip_code are passed and ignores them."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
        strict=False,
    )

    with pytest.warns(UnsupportedParameterWarning) as record:
        proxy = provider.get_proxy(country="US", state="California", zip_code="90001")

    warned_params = {str(w.message).split("'")[1] for w in record}
    assert warned_params == {"state", "zip_code"}
    assert str(proxy) == "http://user1-us-rotate:passw1@p.webshare.io:80"


def test_webshare_residential_sticky_numeric_session_id_custom_range() -> None:
    """Test Webshare residential sticky proxy respects custom sticky_range."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        sticky_range=(100, 200),
    )

    proxy = provider.get_proxy(sticky=True)
    url = str(proxy)
    assert url.startswith("http://user1-")
    assert url.endswith(":passw1@p.webshare.io:80")
    token = url[len("http://user1-") : -len(":passw1@p.webshare.io:80")]
    assert token.isdigit()
    assert 100 <= int(token) <= 200


def test_webshare_datacenter_sticky_with_sticky_range_succeeds() -> None:
    """Test Webshare datacenter sticky proxy generates numeric ID within user range."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
        sticky_range=25,
    )

    proxy = provider.get_proxy(sticky=True)
    url = str(proxy)
    assert url.startswith("http://user1-")
    assert url.endswith(":passw1@p.webshare.io:80")
    token = url[len("http://user1-") : -len(":passw1@p.webshare.io:80")]
    assert token.isdigit()
    assert 1 <= int(token) <= 25


def test_webshare_isp_sticky_with_sticky_range_succeeds() -> None:
    """Test Webshare ISP sticky proxy generates numeric ID within user range."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
        sticky_range=(10, 20),
    )

    proxy = provider.get_proxy(sticky=True, country="US")
    url = str(proxy)
    assert url.startswith("http://user1-us-")
    assert url.endswith(":passw1@p.webshare.io:80")
    token = url[len("http://user1-us-") : -len(":passw1@p.webshare.io:80")]
    assert token.isdigit()
    assert 10 <= int(token) <= 20


def test_webshare_isp_rotating_with_country() -> None:
    """Test Webshare ISP rotating proxy generates rotate token with country."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(sticky=False, country="US")
    assert str(proxy) == "http://user1-us-rotate:passw1@p.webshare.io:80"


@pytest.mark.parametrize(
    "pool_type",
    [ProxyPoolType.DATACENTER, ProxyPoolType.ISP],
)
def test_webshare_datacenter_and_isp_sticky_without_range_raises_configuration_error(
    pool_type: ProxyPoolType,
) -> None:
    """Test Webshare datacenter and ISP pools raise ConfigurationError if sticky requested without range."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=pool_type,
        username="user1",
        password="passw1",
    )

    with pytest.raises(
        ConfigurationError, match=r"Sticky session ID range.*is invalid"
    ):
        provider.get_proxy(sticky=True)


def test_provider_host_and_port_override_in_init() -> None:
    """Test that custom host_override and port_override override defaults."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        host_override="my.custom.gateway.com",
        port_override=9999,
    )

    proxy = provider.get_proxy()
    assert proxy.host == "my.custom.gateway.com"
    assert proxy.port == 9999
    assert "my.custom.gateway.com:9999" in str(proxy)


PORT_RANGE_YAML = """
name: custom_dataimpulse
supported_protocols: [http, https, socks5]
common:
  hosts: {default: gw.dataimpulse.com}
  ports:
    http: 823
    https: 823
    socks5: 824
  auth_format:
    target: username
    base_separator: "__"
    separator: ";"
    default_style: kv
    kv_separator: "."
    param_order:
      - user
      - country
    main_params:
      user:
        style: value_only
  rotation:
    sticky:
      strategy: port_range
      min_port: 10000
      max_port: 19999
pools:
  residential:
    supported_main_params: [country]
"""


def test_port_range_sticky_strategy_selects_port_in_range(tmp_path: Path) -> None:
    """Test sticky strategy with port_range selects random port between min_port and max_port."""
    config_file = tmp_path / "dataimpulse_port_range.yaml"
    config_file.write_text(PORT_RANGE_YAML, encoding="utf-8")

    provider = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    proxy = provider.get_proxy(sticky=True)

    assert 10000 <= proxy.port <= 19999
    assert proxy.host == "gw.dataimpulse.com"
    assert proxy.username == "user1"
    assert proxy.password == "passw1"
    assert str(proxy) == f"http://user1:passw1@gw.dataimpulse.com:{proxy.port}"


def test_port_range_sticky_invalid_range_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test port_range with min_port > max_port raises ConfigurationError at initialization."""
    bad_yaml = PORT_RANGE_YAML.replace("min_port: 10000", "min_port: 25000")
    config_file = tmp_path / "dataimpulse_bad_range.yaml"
    config_file.write_text(bad_yaml, encoding="utf-8")

    with pytest.raises(ConfigurationError, match="Invalid port range"):
        RotatingProxyProvider.from_config(
            config_file,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
        )


def test_port_range_sticky_missing_bounds_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test port_range with missing min_port or max_port raises ConfigurationError."""
    bad_yaml = PORT_RANGE_YAML.replace("max_port: 19999", "max_port: null")
    config_file = tmp_path / "dataimpulse_null_port.yaml"
    config_file.write_text(bad_yaml, encoding="utf-8")

    provider = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    with pytest.raises(ConfigurationError, match="Invalid port range"):
        provider.get_proxy(sticky=True)


def test_iproyal_country_name_and_alpha3_normalization() -> None:
    """Test country passed as full name or alpha-3 code normalizes to us."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy_name = provider.get_proxy(country="United States", state="NY")
    assert "country-us_state-newyork" in str(proxy_name)

    proxy_alpha3 = provider.get_proxy(country="USA", state="NY")
    assert "country-us_state-newyork" in str(proxy_alpha3)


def test_iproyal_state_subdivision_name_resolves_to_compact_name() -> None:
    """Test passing full state name like 'New York' to IPRoyal resolves to 'state-newyork'."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(country="US", state="New York")
    assert "country-us_state-newyork" in str(proxy)


def test_dataimpulse_int_zip_and_whitespace_city() -> None:
    """Test DataImpulse correctly handles integer zip_code and whitespace in city."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(
        country="US",
        state="NY",
        city="  New York  ",
        zip_code=10001,
    )
    url = str(proxy)
    assert "cr.us;state.newyork;city.newyork" in proxy.username
    assert "zip.10001" in proxy.username
    assert "cr.us%3Bstate.newyork%3Bcity.newyork" in url
    assert "zip.10001" in url


@pytest.mark.parametrize(
    ("kwargs", "error_match"),
    [
        ({"country": "InvalidLand"}, "Unknown country"),
        ({"sticky": True, "lifetime": -10}, "Lifetime"),
        (
            {"sticky": False, "lifetime": 10},
            "Parameter 'lifetime' requires 'sticky=True'",
        ),
        ({"asn": "invalid_asn"}, "Invalid ASN"),
        ({"os": "solaris"}, "operating system"),
        ({"state": "NY"}, "State requires country to be specified"),
        ({"country": "US", "state": "InvalidState"}, "Unknown subdivision"),
        ({"city": "New York"}, "City requires country to be specified"),
        ({"country": "US", "city": ""}, "City cannot be empty"),
        ({"country": "US", "city": 123}, "City must be a string"),
        ({"zip_code": 10001}, "Zip code requires country to be specified"),
        ({"country": "US", "zip_code": True}, "Zip code cannot be a boolean"),
        ({"country": "US", "zip_code": 0}, "Zip code must be greater than 0"),
        ({"country": "US", "zip_code": ""}, "Zip code cannot be empty"),
    ],
)
def test_get_proxy_invalid_parameters_raises_value_error(
    kwargs: dict[str, object], error_match: str
) -> None:
    """Test passing invalid parameter values to get_proxy raises ValidationError."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    with pytest.raises(ValidationError, match=error_match):
        provider.get_proxy(**kwargs)


def test_oxylabs_residential_rotating_default_parameters_produces_correct_connection() -> (
    None
):
    """Test OxyLabs residential rotating proxy with default parameters produces customer- prefix."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy()
    assert str(proxy) == "http://customer-user1:passw1@pr.oxylabs.io:7777"
    assert proxy.host == "pr.oxylabs.io"
    assert proxy.port == 7777
    assert proxy.protocol == ProxyServerProtocol.HTTP
    assert proxy.username == "customer-user1"
    assert proxy.password == "passw1"


def test_oxylabs_residential_sticky_all_parameters_produces_correct_url() -> None:
    """Test OxyLabs residential sticky proxy with all supported parameters."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(
        sticky=True,
        lifetime=45,
        country="US",
        state="California",
        city="Los Angeles",
        zip_code="90210",
        asn=21928,
        os="windows",
    )
    url = str(proxy)
    assert url.startswith(
        "http://customer-user1-cc-US-st-us_california-city-los_angeles-postalcode-90210-ASN-21928-platform-windows-sessid-"
    )
    assert "-sesstime-45:passw1@pr.oxylabs.io:7777" in url
    assert proxy.port == 7777


def test_oxylabs_mobile_rotating_and_sticky_produces_correct_url() -> None:
    """Test OxyLabs mobile pool for both rotating and sticky sessions."""
    provider = RotatingProxyProvider(
        provider_name="oxylabs",
        proxy_pool="mobile",
        username="user1",
        password="passw1",
    )
    rotating = provider.get_proxy(country="DE", city="Berlin")
    assert (
        str(rotating)
        == "http://customer-user1-cc-DE-city-berlin:passw1@pr.oxylabs.io:7777"
    )

    sticky = provider.get_proxy(
        sticky=True,
        lifetime=20,
        country="US",
        state="New York",
        asn=12345,
    )
    url = str(sticky)
    assert url.startswith(
        "http://customer-user1-cc-US-st-us_new_york-ASN-12345-sessid-"
    )
    assert "-sesstime-20:passw1@pr.oxylabs.io:7777" in url


def test_oxylabs_datacenter_rotating_and_sticky_port_range_produces_correct_ports() -> (
    None
):
    """Test OxyLabs datacenter pool rotating uses port 8000 and sticky uses port range 8001-63000."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
    )
    rotating = provider.get_proxy(country="US")
    assert str(rotating) == "http://user-user1-country-US:passw1@dc.oxylabs.io:8000"
    assert rotating.port == 8000

    sticky = provider.get_proxy(sticky=True, country="US")
    assert 8001 <= sticky.port <= 63000
    assert (
        str(sticky)
        == f"http://user-user1-country-US:passw1@dc.oxylabs.io:{sticky.port}"
    )


def test_oxylabs_user_already_has_prefix_does_not_duplicate_prefix() -> None:
    """Test passing already-prefixed username does not duplicate prefix."""
    provider_res = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="customer-user1",
        password="passw1",
    )
    assert provider_res.get_proxy().username == "customer-user1"

    provider_dc = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user-user1",
        password="passw1",
    )
    assert provider_dc.get_proxy().username == "user-user1"


@pytest.mark.parametrize(
    ("protocol_input", "expected_protocol"),
    [
        (ProxyServerProtocol.HTTP, ProxyServerProtocol.HTTP),
        (ProxyServerProtocol.HTTPS, ProxyServerProtocol.HTTPS),
        (ProxyServerProtocol.SOCKS5, ProxyServerProtocol.SOCKS5),
        ("socks5", ProxyServerProtocol.SOCKS5),
    ],
)
def test_oxylabs_residential_protocols_supported_correct_protocol(
    protocol_input: ProxyServerProtocol | str,
    expected_protocol: ProxyServerProtocol,
) -> None:
    """Test OxyLabs residential supports HTTP, HTTPS, and SOCKS5 on port 7777."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(protocol=protocol_input)
    assert proxy.protocol == expected_protocol
    assert proxy.port == 7777


def test_oxylabs_unsupported_parameters_raises_or_warns() -> None:
    """Test OxyLabs edge cases: datacenter lifetime error, mobile os warning, and non-US state error."""
    # 1. Datacenter pool does not support lifetime
    provider_dc = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
    )
    with pytest.raises(UnsupportedParameterError, match="lifetime"):
        provider_dc.get_proxy(sticky=True, lifetime=30)

    # 2. Mobile pool does not support OS, emits warning and ignores it when lenient
    provider_mob = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning, match="os"):
        proxy_mob = provider_mob.get_proxy(os="windows")
    assert "platform" not in str(proxy_mob)

    # 3. Residential pool state requires allowed country US
    provider_res = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    with pytest.raises(UnsupportedParameterError, match="only supported for"):
        provider_res.get_proxy(country="DE", state="Bayern")

    # 4. Mobile pool does not support geohash_fallback
    with pytest.raises(
        UnsupportedParameterError,
        match=r"Extra parameter 'geohash_fallback' is not supported",
    ):
        provider_res_mob = RotatingProxyProvider(
            provider_name=ProxyProviderName.OXYLABS,
            proxy_pool=ProxyPoolType.MOBILE,
            username="user1",
            password="passw1",
        )
        provider_res_mob.get_proxy(extra_params={"geohash_fallback": "2svd"})


def test_oxylabs_residential_extra_params_geohash_fallback() -> None:
    """Test OxyLabs residential supports geohash_fallback extra parameter."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(extra_params={"geohash_fallback": "2svd"})
    assert (
        str(proxy)
        == "http://customer-user1-geohash_fallback-2svd:passw1@pr.oxylabs.io:7777"
    )


def test_packetstream_residential_rotating_default_parameters() -> None:
    """Test PacketStream residential rotating proxy with default parameters produces clean auth key."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="auth_key_1",
    )
    proxy = provider.get_proxy()
    assert str(proxy) == "http://user1:auth_key_1@proxy.packetstream.io:31112"
    assert proxy.host == "proxy.packetstream.io"
    assert proxy.port == 31112
    assert proxy.protocol == ProxyServerProtocol.HTTP
    assert proxy.username == "user1"
    assert proxy.password == "auth_key_1"


@pytest.mark.parametrize(
    ("protocol_input", "expected_protocol", "expected_port"),
    [
        (ProxyServerProtocol.HTTP, ProxyServerProtocol.HTTP, 31112),
        (ProxyServerProtocol.HTTPS, ProxyServerProtocol.HTTPS, 31111),
        (ProxyServerProtocol.SOCKS5, ProxyServerProtocol.SOCKS5, 31113),
        ("https", ProxyServerProtocol.HTTPS, 31111),
        ("socks5", ProxyServerProtocol.SOCKS5, 31113),
    ],
)
def test_packetstream_protocols_select_correct_ports(
    protocol_input: object,
    expected_protocol: ProxyServerProtocol,
    expected_port: int,
) -> None:
    """Test PacketStream gateway routes to 31112 for HTTP, 31111 for HTTPS, 31113 for SOCKS5."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="auth_key_1",
    )
    proxy = provider.get_proxy(protocol=protocol_input)
    assert proxy.protocol == expected_protocol
    assert proxy.port == expected_port


@pytest.mark.parametrize(
    ("country_input", "expected_country_tag"),
    [
        ("US", "country-US"),
        ("United States", "country-US"),
        ("de", "country-DE"),
        ("Germany", "country-DE"),
    ],
)
def test_packetstream_country_targeting_uppercases_alpha2(
    country_input: str, expected_country_tag: str
) -> None:
    """Test PacketStream country targeting formats uppercase ISO alpha-2 code."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="auth_key_1",
    )
    proxy = provider.get_proxy(country=country_input)
    assert (
        str(proxy)
        == f"http://user1:auth_key_1_{expected_country_tag}@proxy.packetstream.io:31112"
    )


def test_packetstream_sticky_session_generates_session_modifier() -> None:
    """Test PacketStream sticky session appends session modifier with 8-char id."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="auth_key_1",
    )
    proxy = provider.get_proxy(sticky=True)
    assert proxy.password.startswith("auth_key_1_session-")
    assert len(proxy.password.split("session-")[-1]) == 8


def test_packetstream_combined_country_and_sticky_session() -> None:
    """Test PacketStream with both country targeting and sticky session."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="auth_key_1",
    )
    proxy = provider.get_proxy(country="DE", sticky=True)
    assert proxy.password.startswith("auth_key_1_country-DE_session-")
    assert str(proxy).startswith("http://user1:auth_key_1_country-DE_session-")
    assert str(proxy).endswith("@proxy.packetstream.io:31112")


def test_packetstream_unsupported_pools_raise_unsupported_pool_error() -> None:
    """Test PacketStream raises UnsupportedPoolError for non-residential pools."""
    with pytest.raises(UnsupportedPoolError, match="mobile"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.PACKETSTREAM,
            proxy_pool=ProxyPoolType.MOBILE,
            username="user1",
            password="auth_key_1",
        )

    with pytest.raises(UnsupportedPoolError, match="datacenter"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.PACKETSTREAM,
            proxy_pool=ProxyPoolType.DATACENTER,
            username="user1",
            password="auth_key_1",
        )


def test_packetstream_custom_lifetime_raises_unsupported_parameter_error() -> None:
    """Test PacketStream raises UnsupportedParameterError when explicit custom lifetime is provided."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="auth_key_1",
    )
    with pytest.raises(UnsupportedParameterError, match="lifetime"):
        provider.get_proxy(sticky=True, lifetime=30)


def test_packetstream_unsupported_optional_parameters_warn_and_ignored() -> None:
    """Test unsupported optional parameters (city, state, zip_code, asn, os) emit warning and are ignored."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="auth_key_1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning) as recorded_warnings:
        proxy = provider.get_proxy(
            country="US",
            state="California",
            city="Los Angeles",
            zip_code="90210",
            asn=12345,
            os="windows",
        )

    # All 5 optional unsupported parameters must emit warnings
    warned_params = {str(w.message).split("'")[1] for w in recorded_warnings}
    assert warned_params == {"state", "city", "zip_code", "asn", "os"}

    # Proxy URL should only have country parameter
    assert (
        str(proxy) == "http://user1:auth_key_1_country-US@proxy.packetstream.io:31112"
    )


@pytest.mark.parametrize(
    ("lifetime_input", "expected_tag"),
    [
        ("30s", "_lifetime-30s@geo.iproyal.com:12321"),
        ("2h", "_lifetime-2h@geo.iproyal.com:12321"),
        ("1d", "_lifetime-24h@geo.iproyal.com:12321"),
        (timedelta(minutes=90), "_lifetime-90m@geo.iproyal.com:12321"),
        (timedelta(hours=3), "_lifetime-3h@geo.iproyal.com:12321"),
    ],
)
def test_iproyal_lifetime_various_units_optimal_unit_formatting(
    lifetime_input: int | str | timedelta, expected_tag: str
) -> None:
    """Test IPRoyal lifetime with duration strings and timedeltas produces optimal unit in proxy string."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=True, lifetime=lifetime_input)
    assert str(proxy).endswith(expected_tag)


@pytest.mark.parametrize(
    ("lifetime_input", "expected_sessttl"),
    [
        ("90s", ";sessttl.2:"),
        ("2h", ";sessttl.120:"),
        (timedelta(seconds=45), ";sessttl.1:"),
        (timedelta(hours=1), ";sessttl.60:"),
    ],
)
def test_dataimpulse_lifetime_various_units_converts_to_ceiling_minutes(
    lifetime_input: int | str | timedelta, expected_sessttl: str
) -> None:
    """Test DataImpulse converts lifetime to integer minutes rounding up."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=True, lifetime=lifetime_input)
    assert expected_sessttl.rstrip(":") in proxy.username
    assert expected_sessttl.replace(";", "%3B") in str(proxy)


@pytest.mark.parametrize(
    ("lifetime_input", "expected_sesstime"),
    [
        ("90s", "-sesstime-2:"),
        ("2h", "-sesstime-120:"),
        (timedelta(seconds=45), "-sesstime-1:"),
        (timedelta(minutes=60), "-sesstime-60:"),
    ],
)
def test_oxylabs_lifetime_various_units_converts_to_ceiling_minutes(
    lifetime_input: int | str | timedelta, expected_sesstime: str
) -> None:
    """Test OxyLabs converts lifetime to ceiling integer minutes without suffix."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=True, lifetime=lifetime_input)
    assert expected_sesstime in str(proxy)


def test_oxylabs_isp_rotating_default_parameters_produces_correct_connection() -> None:
    """Test OxyLabs ISP rotating proxy defaults to port 8000 and user- username prefix."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy()
    assert str(proxy) == "http://user-user1:passw1@isp.oxylabs.io:8000"
    assert proxy.host == "isp.oxylabs.io"
    assert proxy.port == 8000
    assert proxy.protocol == ProxyServerProtocol.HTTP
    assert proxy.username == "user-user1"
    assert proxy.password == "passw1"


def test_oxylabs_isp_rotating_with_country_targeting() -> None:
    """Test OxyLabs ISP proxy with country parameter formats country-CODE."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
    )
    proxy_us = provider.get_proxy(country="US")
    assert str(proxy_us) == "http://user-user1-country-US:passw1@isp.oxylabs.io:8000"

    proxy_de = provider.get_proxy(country="Germany")
    assert str(proxy_de) == "http://user-user1-country-DE:passw1@isp.oxylabs.io:8000"


def test_oxylabs_isp_sticky_port_range_produces_correct_ports() -> None:
    """Test OxyLabs ISP sticky session selects random port in range 8001-63000."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=True)
    assert 8001 <= proxy.port <= 63000
    assert str(proxy) == f"http://user-user1:passw1@isp.oxylabs.io:{proxy.port}"

    proxy_country = provider.get_proxy(sticky=True, country="US")
    assert 8001 <= proxy_country.port <= 63000
    assert (
        str(proxy_country)
        == f"http://user-user1-country-US:passw1@isp.oxylabs.io:{proxy_country.port}"
    )


@pytest.mark.parametrize(
    ("protocol_input", "expected_protocol"),
    [
        (ProxyServerProtocol.HTTP, ProxyServerProtocol.HTTP),
        (ProxyServerProtocol.HTTPS, ProxyServerProtocol.HTTPS),
        (ProxyServerProtocol.SOCKS5, ProxyServerProtocol.SOCKS5),
        ("https", ProxyServerProtocol.HTTPS),
        ("socks5", ProxyServerProtocol.SOCKS5),
    ],
)
def test_oxylabs_isp_protocols_supported_correct_protocol(
    protocol_input: object,
    expected_protocol: ProxyServerProtocol,
) -> None:
    """Test OxyLabs ISP pool supports HTTP, HTTPS, and SOCKS5."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(protocol=protocol_input)
    assert proxy.protocol == expected_protocol
    assert proxy.port == 8000


def test_oxylabs_isp_unsupported_parameters_raises_or_warns() -> None:
    """Test OxyLabs ISP rejects lifetime with error and warns for optional parameters."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
    )
    # lifetime raises UnsupportedParameterError
    with pytest.raises(UnsupportedParameterError, match="lifetime"):
        provider.get_proxy(sticky=True, lifetime=30)

    # Optional unsupported parameters emit warnings and are ignored when lenient
    with pytest.warns(UnsupportedParameterWarning) as recorded_warnings:
        proxy = provider.get_proxy(
            country="US",
            state="California",
            city="Los Angeles",
            zip_code="90210",
            asn=12345,
            os="windows",
            strict=False,
        )

    warned_params = {str(w.message).split("'")[1] for w in recorded_warnings}
    assert warned_params == {"state", "city", "zip_code", "asn", "os"}
    assert str(proxy) == "http://user-user1-country-US:passw1@isp.oxylabs.io:8000"


@pytest.mark.parametrize(
    "provider_name",
    [
        ProxyProviderName.IPROYAL,
        ProxyProviderName.DATAIMPULSE,
        ProxyProviderName.PACKETSTREAM,
    ],
)
def test_other_providers_reject_isp_pool_raises_unsupported_pool_error(
    provider_name: ProxyProviderName,
) -> None:
    """Test providers that do not configure ISP pool raise UnsupportedPoolError upon initialization."""
    with pytest.raises(UnsupportedPoolError, match="isp"):
        RotatingProxyProvider(
            provider_name=provider_name,
            proxy_pool=ProxyPoolType.ISP,
            username="user1",
            password="passw1",
        )


# ===========================================================================
# Decodo Provider Tests
# ===========================================================================


def test_decodo_residential_rotating_without_session() -> None:
    """Test Decodo residential rotating proxy formats clean credentials with default port 7000."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=False)
    assert str(proxy) == "http://user-user1:passw1@gate.decodo.com:7000"
    assert proxy.host == "gate.decodo.com"
    assert proxy.port == 7000
    assert proxy.protocol == ProxyServerProtocol.HTTP

    proxy_params = provider.get_proxy(
        sticky=False,
        country="US",
        city="New York",
    )
    assert (
        str(proxy_params)
        == "http://user-user1-country-us-city-new_york:passw1@gate.decodo.com:7000"
    )

    proxy_asn = provider.get_proxy(sticky=False, asn=12345)
    assert str(proxy_asn) == "http://user-user1-asn-12345:passw1@gate.decodo.com:7000"


def test_decodo_residential_sticky_session_and_duration() -> None:
    """Test Decodo residential sticky proxy generates session ID and duration in minutes."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(
        sticky=True,
        lifetime=30,
        country="US",
        city="New York",
    )
    url = str(proxy)
    assert url.startswith("http://user-user1-country-us-city-new_york-session-")
    assert url.endswith("-sessionduration-30:passw1@gate.decodo.com:7000")
    # Verify session token length is 8
    parts = url.split("@")[0].split("-")
    sess_idx = parts.index("session")
    session_id = parts[sess_idx + 1]
    assert len(session_id) == 8

    # Without lifetime or default_lifetime, sessionduration is omitted
    proxy_default = provider.get_proxy(sticky=True)
    assert str(proxy_default).startswith("http://user-user1-session-")
    assert str(proxy_default).endswith(":passw1@gate.decodo.com:7000")
    assert "sessionduration" not in str(proxy_default)

    # Explicit 60m lifetime should format as sessionduration-60
    proxy_60m = provider.get_proxy(sticky=True, lifetime=60)
    assert "-sessionduration-60:" in str(proxy_60m)

    # Timedelta lifetime (e.g. 2 hours) should format as sessionduration-120
    proxy_td = provider.get_proxy(sticky=True, lifetime=timedelta(hours=2))
    assert "-sessionduration-120:" in str(proxy_td)


@pytest.mark.parametrize(
    ("os_input", "expected_token"),
    [
        (OSType.WINDOWS, "os-windows"),
        ("windows", "os-windows"),
        (OSType.MACOS, "os-macos"),
        ("macos", "os-macos"),
        (OSType.LINUX, "os-linux"),
        ("linux", "os-linux"),
        (OSType.ANDROID, "os-android"),
        ("android", "os-android"),
        (OSType.IOS, "os-ios"),
        ("ios", "os-ios"),
    ],
)
def test_decodo_residential_os_targeting(
    os_input: object,
    expected_token: str,
) -> None:
    """Test Decodo residential supports OS fingerprint targeting."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(os=os_input)
    assert (
        str(proxy) == f"http://user-user1-{expected_token}:passw1@gate.decodo.com:7000"
    )


def test_decodo_residential_state_and_zip_code_us_constraints() -> None:
    """Test Decodo residential formats state with us_ prefix and enforces US-only for state and zip."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(
        country="US",
        state="California",
        zip_code=90210,
    )
    assert (
        str(proxy)
        == "http://user-user1-country-us-state-us_california-zip-90210:passw1@gate.decodo.com:7000"
    )

    # State for non-US country raises UnsupportedParameterError
    with pytest.raises(UnsupportedParameterError, match="state"):
        provider.get_proxy(country="DE", state="Bayern")

    # Zip code for non-US country raises UnsupportedParameterError
    with pytest.raises(UnsupportedParameterError, match="zip_code"):
        provider.get_proxy(country="DE", zip_code="80331")


def test_decodo_mobile_rotating_and_sticky() -> None:
    """Test Decodo mobile pool generates rotating and sticky proxies correctly."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
        strict=False,
    )
    proxy_rot = provider.get_proxy(sticky=False, country="GB")
    assert str(proxy_rot) == "http://user-user1-country-gb:passw1@gate.decodo.com:7000"

    proxy_sticky = provider.get_proxy(sticky=True, lifetime=15, country="GB")
    assert str(proxy_sticky).startswith("http://user-user1-country-gb-session-")
    assert str(proxy_sticky).endswith("-sessionduration-15:passw1@gate.decodo.com:7000")


def test_decodo_mobile_os_unsupported_warning() -> None:
    """Test Decodo mobile warns and ignores os parameter."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning, match="os"):
        proxy = provider.get_proxy(os=OSType.ANDROID)

    assert str(proxy) == "http://user-user1:passw1@gate.decodo.com:7000"


def test_decodo_isp_rotating_and_sticky() -> None:
    """Test Decodo ISP rotating uses port 10000, and sticky uses port range 10001-63000."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
    )
    proxy_rot = provider.get_proxy(sticky=False)
    assert proxy_rot.port == 10000
    assert str(proxy_rot) == "http://user-user1:passw1@isp.decodo.com:10000"

    proxy_sticky = provider.get_proxy(sticky=True)
    assert 10001 <= proxy_sticky.port <= 63000
    assert (
        str(proxy_sticky)
        == f"http://user-user1:passw1@isp.decodo.com:{proxy_sticky.port}"
    )


def test_decodo_isp_state_without_us_prefix_us_only() -> None:
    """Test Decodo ISP formats states without us_ prefix and restricts states to US."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
    )
    proxy_us = provider.get_proxy(country="US", state="California")
    assert (
        str(proxy_us)
        == "http://user-user1-country-us-state-california:passw1@isp.decodo.com:10000"
    )

    with pytest.raises(UnsupportedParameterError, match="state"):
        provider.get_proxy(country="DE", state="Bayern")


def test_decodo_isp_unsupported_parameters_raises_or_warns() -> None:
    """Test Decodo ISP rejects lifetime with error and warns for zip_code and os."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
    )
    with pytest.raises(UnsupportedParameterError, match="lifetime"):
        provider.get_proxy(sticky=True, lifetime=30)

    with pytest.warns(UnsupportedParameterWarning) as recorded_warnings:
        proxy = provider.get_proxy(
            country="US",
            zip_code="90210",
            os="windows",
            strict=False,
        )

    warned_params = {str(w.message).split("'")[1] for w in recorded_warnings}
    assert warned_params == {"zip_code", "os"}
    assert str(proxy) == "http://user-user1-country-us:passw1@isp.decodo.com:10000"


def test_decodo_datacenter_rotating_and_sticky() -> None:
    """Test Decodo Datacenter pool formats rotating and sticky proxies correctly."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
    )
    proxy_rot = provider.get_proxy(sticky=False, country="US", city="Miami")
    assert proxy_rot.port == 10000
    assert (
        str(proxy_rot)
        == "http://user-user1-country-us-city-miami:passw1@dc.decodo.com:10000"
    )

    proxy_sticky = provider.get_proxy(sticky=True)
    assert 10001 <= proxy_sticky.port <= 63000
    assert (
        str(proxy_sticky)
        == f"http://user-user1:passw1@dc.decodo.com:{proxy_sticky.port}"
    )


def test_decodo_datacenter_state_and_unsupported_params() -> None:
    """Test Decodo Datacenter handles state without prefix and rejects/warns appropriately."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
    )
    proxy_state = provider.get_proxy(country="US", state="Florida")
    assert (
        str(proxy_state)
        == "http://user-user1-country-us-state-florida:passw1@dc.decodo.com:10000"
    )

    with pytest.raises(UnsupportedParameterError, match="state"):
        provider.get_proxy(country="DE", state="Bayern")

    with pytest.raises(UnsupportedParameterError, match="lifetime"):
        provider.get_proxy(sticky=True, lifetime=60)

    with pytest.warns(UnsupportedParameterWarning) as recorded_warnings:
        proxy = provider.get_proxy(
            country="US", zip_code="33101", os="linux", strict=False
        )

    warned_params = {str(w.message).split("'")[1] for w in recorded_warnings}
    assert warned_params == {"zip_code", "os"}
    assert str(proxy) == "http://user-user1-country-us:passw1@dc.decodo.com:10000"


@pytest.mark.parametrize(
    ("protocol_input", "expected_protocol"),
    [
        (ProxyServerProtocol.HTTP, ProxyServerProtocol.HTTP),
        (ProxyServerProtocol.HTTPS, ProxyServerProtocol.HTTPS),
        (ProxyServerProtocol.SOCKS5, ProxyServerProtocol.SOCKS5),
        ("https", ProxyServerProtocol.HTTPS),
        ("socks5", ProxyServerProtocol.SOCKS5),
    ],
)
def test_decodo_protocols_supported_correct_protocol(
    protocol_input: object,
    expected_protocol: ProxyServerProtocol,
) -> None:
    """Test Decodo supports HTTP, HTTPS, and SOCKS5 across pools."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(protocol=protocol_input)
    assert proxy.protocol == expected_protocol
    assert proxy.port == 7000


# ===========================================================================
# SOAX Provider Tests
# ===========================================================================


def test_soax_residential_rotating_default_parameters_produces_network_res() -> None:
    """Test SOAX residential rotating proxy defaults network to 'res' and omits base username."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="any_user",
        password="package_key_1",
    )
    proxy = provider.get_proxy(sticky=False)
    assert str(proxy) == "http://network-res:package_key_1@proxy.soax.com:1337"
    assert proxy.host == "proxy.soax.com"
    assert proxy.port == 1337
    assert proxy.protocol == ProxyServerProtocol.HTTP
    assert proxy.username == "network-res"
    assert proxy.password == "package_key_1"


def test_soax_residential_rotating_with_country_targeting() -> None:
    """Test SOAX residential rotating proxy formats ISO alpha-2 country code."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="any_user",
        password="package_key_1",
    )
    proxy_us = provider.get_proxy(country="US")
    assert (
        str(proxy_us)
        == "http://network-res-country-us:package_key_1@proxy.soax.com:1337"
    )

    proxy_de = provider.get_proxy(country="Germany")
    assert (
        str(proxy_de)
        == "http://network-res-country-de:package_key_1@proxy.soax.com:1337"
    )


def test_soax_residential_sticky_session_and_lifetime() -> None:
    """Test SOAX residential sticky proxy formats 8-char session ID and rotate-timed_<seconds>."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="any_user",
        password="package_key_1",
    )
    # Without lifetime or default_lifetime, rotate-timed is omitted
    proxy_default = provider.get_proxy(sticky=True)
    url_default = str(proxy_default)
    assert url_default.startswith("http://network-res-session-")
    assert url_default.endswith(":package_key_1@proxy.soax.com:1337")
    assert "rotate-timed" not in url_default
    session_id = url_default.split("session-")[1].split(":")[0]
    assert len(session_id) == 8

    # Explicit integer minutes: 30 minutes -> 1800 seconds
    proxy_30m = provider.get_proxy(sticky=True, lifetime=30, country="US")
    assert "-rotate-timed_1800:package_key_1@proxy.soax.com:1337" in str(proxy_30m)
    assert str(proxy_30m).startswith("http://network-res-country-us-session-")

    # Timedelta lifetime: 2 hours -> 7200 seconds
    proxy_2h = provider.get_proxy(
        sticky=True, lifetime=timedelta(hours=2), country="US"
    )
    assert "-rotate-timed_7200:" in str(proxy_2h)

    # String duration lifetime: 90 seconds -> 90 seconds
    proxy_90s = provider.get_proxy(sticky=True, lifetime="90s", country="US")
    assert "-rotate-timed_90:" in str(proxy_90s)


def test_soax_residential_targeting_parameters() -> None:
    """Test SOAX residential targeting parameters (region, city, zip, asn) formatting and ordering."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="any_user",
        password="package_key_1",
    )
    proxy = provider.get_proxy(
        country="US",
        state="New York",
        city="New York",
        zip_code=10001,
        asn=12345,
    )
    assert (
        str(proxy)
        == "http://network-res-country-us-region-new_york-city-new_york-zip-10001-asn-12345:package_key_1@proxy.soax.com:1337"
    )


def test_soax_mobile_rotating_and_sticky() -> None:
    """Test SOAX mobile pool includes network-mob prefix and handles rotating and sticky."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.MOBILE,
        username="any_user",
        password="package_key_1",
    )
    # Rotating without country -> network-mob
    proxy_rot_default = provider.get_proxy(sticky=False)
    assert (
        str(proxy_rot_default) == "http://network-mob:package_key_1@proxy.soax.com:1337"
    )

    # Rotating with country -> network-mob-country-us
    proxy_rot_us = provider.get_proxy(sticky=False, country="US")
    assert (
        str(proxy_rot_us)
        == "http://network-mob-country-us:package_key_1@proxy.soax.com:1337"
    )

    # Sticky with custom lifetime
    proxy_sticky = provider.get_proxy(sticky=True, lifetime=15, country="GB")
    url_sticky = str(proxy_sticky)
    assert url_sticky.startswith("http://network-mob-country-gb-session-")
    assert url_sticky.endswith("-rotate-timed_900:package_key_1@proxy.soax.com:1337")
    session_id = url_sticky.split("session-")[1].split("-rotate-timed_")[0]
    assert len(session_id) == 8


def test_soax_unsupported_pools_raise_unsupported_pool_error() -> None:
    """Test SOAX raises UnsupportedPoolError for datacenter and isp pools."""
    with pytest.raises(UnsupportedPoolError, match="datacenter"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.SOAX,
            proxy_pool=ProxyPoolType.DATACENTER,
            username="any_user",
            password="package_key_1",
        )

    with pytest.raises(UnsupportedPoolError, match="isp"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.SOAX,
            proxy_pool=ProxyPoolType.ISP,
            username="any_user",
            password="package_key_1",
        )


def test_soax_unsupported_os_parameter_warns_and_ignored() -> None:
    """Test SOAX emits UnsupportedParameterWarning for os parameter and ignores it when lenient."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="any_user",
        password="package_key_1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning, match="os"):
        proxy = provider.get_proxy(country="US", os=OSType.WINDOWS)

    assert (
        str(proxy) == "http://network-res-country-us:package_key_1@proxy.soax.com:1337"
    )


@pytest.mark.parametrize(
    ("protocol_input", "expected_protocol"),
    [
        (ProxyServerProtocol.HTTP, ProxyServerProtocol.HTTP),
        (ProxyServerProtocol.HTTPS, ProxyServerProtocol.HTTPS),
        (ProxyServerProtocol.SOCKS5, ProxyServerProtocol.SOCKS5),
        ("https", ProxyServerProtocol.HTTPS),
        ("socks5", ProxyServerProtocol.SOCKS5),
    ],
)
def test_soax_protocols_supported_correct_protocol(
    protocol_input: object,
    expected_protocol: ProxyServerProtocol,
) -> None:
    """Test SOAX supports HTTP, HTTPS, and SOCKS5 across pools on port 1337."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="any_user",
        password="package_key_1",
    )
    proxy = provider.get_proxy(protocol=protocol_input)
    assert proxy.protocol == expected_protocol
    assert proxy.port == 1337


def test_soax_extra_params_isp_and_rotate_requests() -> None:
    """Test SOAX extra_params formats isp with underscore/lowercase and rotate_requests."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.MOBILE,
        username="any_user",
        password="package_key_1",
    )
    proxy = provider.get_proxy(
        country="US",
        sticky=True,
        extra_params={"isp": "Verizon Wireless", "rotate_requests": 50},
    )
    url = str(proxy)
    assert "network-mob-country-us-isp-verizon_wireless-session-" in url
    assert "-rotate-requests_50:package_key_1@proxy.soax.com:1337" in url

    proxy_hyphen = provider.get_proxy(
        country="US",
        extra_params={"isp": "T-Mobile"},
    )
    assert (
        str(proxy_hyphen)
        == "http://network-mob-country-us-isp-t_mobile:package_key_1@proxy.soax.com:1337"
    )


def test_get_sticky_with_targeting_matches_get_proxy_sticky() -> None:
    """Test get_sticky() returns identical proxy connection to get_proxy(sticky=True)."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    sticky_conn = provider.get_sticky(
        lifetime=120,
        country="US",
        state="NY",
        city="New York",
    )
    assert "country-us" in sticky_conn.password
    assert "city-newyorkcity" in sticky_conn.password
    assert "lifetime-2h" in sticky_conn.password
    assert "session-" in sticky_conn.password


def test_get_sticky_unsupported_pool_raises_unsupported_parameter_error(
    tmp_path: Path,
) -> None:
    """Test get_sticky() raises UnsupportedParameterError if pool does not support sticky sessions."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts: {default: geo.iproyal.com}
  ports: {default: 12321}
  auth_format:
    target: password
    param_order: [country]
pools:
  residential:
    supported_main_params: [country]
"""
    config_file = tmp_path / "iproyal_no_sticky.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    provider = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    with pytest.raises(
        UnsupportedParameterError, match="Sticky sessions are not supported"
    ):
        provider.get_sticky()


def test_init_protocol_socks5_generates_socks5_proxy() -> None:
    """Test specifying protocol in __init__ defaults get_proxy() without protocol."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        protocol="socks5",
    )
    proxy_default = provider.get_proxy()
    assert proxy_default.protocol == ProxyServerProtocol.SOCKS5
    assert str(proxy_default).startswith("socks5h://")

    proxy_override = provider.get_proxy(protocol=ProxyServerProtocol.HTTP)
    assert proxy_override.protocol == ProxyServerProtocol.HTTP
    assert str(proxy_override).startswith("http://")


def test_init_unsupported_protocol_raises_unsupported_parameter_error() -> None:
    """Test initializing provider with unsupported protocol raises error."""
    with pytest.raises(
        UnsupportedParameterError,
        match="Protocol 'https' is not supported by provider 'webshare'",
    ):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.WEBSHARE,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            protocol="https",
        )


def test_properties_capabilities_return_expected_values() -> None:
    """Test introspection capabilities property on RotatingProxyProvider."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    caps = provider.capabilities
    assert isinstance(caps, PoolCapabilities)
    assert isinstance(caps.params, frozenset)
    assert "country" in caps.params
    assert "city" in caps.params

    assert isinstance(caps.protocols, tuple)
    assert ProxyServerProtocol.HTTP in caps.protocols
    assert ProxyServerProtocol.SOCKS5 in caps.protocols

    assert isinstance(caps.pools, tuple)
    assert ProxyPoolType.RESIDENTIAL in caps.pools
    assert caps.sticky_strategy == StickyStrategy.SESSION_ID
    assert caps.supports_sticky is True
    assert caps.supports_ip_lock is True
    assert caps.supports_lifetime is True
    assert caps.min_lifetime == timedelta(seconds=1)
    assert caps.max_lifetime == timedelta(days=7)
    assert caps.sticky_range_bounds is None

    oxy_dc = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
    )
    assert oxy_dc.capabilities.supports_lifetime is False
    assert oxy_dc.capabilities.min_lifetime is None
    assert oxy_dc.capabilities.max_lifetime is None
    assert oxy_dc.capabilities.sticky_range_bounds == (8001, 63000)

    ws_res = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert ws_res.capabilities.sticky_range_bounds == (1, 99999999)


def test_init_custom_config_path_as_str_loads_config_successfully(
    tmp_path: Path,
) -> None:
    """Test from_config accepts string path, exposes is_custom_provider, and reads custom name."""
    yaml_content = """
name: my_custom_provider
supported_protocols: [http]
common:
  hosts: {default: custom.geo.iproyal.com}
  ports: {default: 8888}
  auth_format:
    target: password
    param_order: [country]
pools:
  residential:
    supported_main_params: [country]
"""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")

    provider = RotatingProxyProvider.from_config(
        str(config_file),
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert provider.is_custom_provider is True
    assert provider.provider_name == "my_custom_provider"
    assert isinstance(provider, ProxyProviderProtocol)
    assert provider.protocol == ProxyServerProtocol.HTTP
    assert provider.lifetime is None
    assert dict(provider.extra_params) == {}
    assert provider.strict is True
    assert provider.is_custom_provider is True
    proxy = provider.get_proxy(country="US")
    assert proxy.host == "custom.geo.iproyal.com"
    assert proxy.port == 8888


def test_from_config_rejects_builtin_provider_name(tmp_path: Path) -> None:
    """Test RotatingProxyProvider.from_config rejects YAML using a built-in provider name."""
    yaml_content = """
name: iproyal
supported_protocols: [http]
common:
  hosts: {default: custom.geo.iproyal.com}
  ports: {default: 8888}
  auth_format:
    target: password
    param_order: [country]
pools:
  residential:
    supported_main_params: [country]
"""
    config_file = tmp_path / "builtin_override.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(
        ConfigurationError,
        match="Custom configuration cannot use built-in provider name 'iproyal'",
    ):
        RotatingProxyProvider.from_config(
            config_file,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
        )


def test_sticky_range_in_init_constrains_and_validates() -> None:
    """Test sticky_range configured on init constrains sticky sessions and validates."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        sticky_range=(42, 42),
    )
    proxy = provider.get_proxy(sticky=True)
    assert "-42" in proxy.username

    with pytest.raises(ValidationError, match="sticky_range"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.WEBSHARE,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            sticky_range="invalid",  # type: ignore[arg-type]
        )


def test_port_range_sticky_range_and_port_override_behavior() -> None:
    """Test sticky_range for PORT_RANGE pools and rotating-only port_override."""
    provider_tuple = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
        port_override=8888,
        sticky_range=(8001, 8010),
    )
    assert provider_tuple.sticky_range == (8001, 8010)
    rotating_proxy = provider_tuple.get_proxy(sticky=False)
    assert rotating_proxy.port == 8888
    sticky_proxy = provider_tuple.get_proxy(sticky=True)
    assert 8001 <= sticky_proxy.port <= 8010

    provider_int = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.ISP,
        username="user1",
        password="passw1",
        sticky_range=10010,
    )
    assert provider_int.sticky_range == (10001, 10010)
    decodo_sticky = provider_int.get_proxy(sticky=True)
    assert 10001 <= decodo_sticky.port <= 10010


def test_port_override_applies_to_sticky_for_session_id_strategy() -> None:
    """Test port_override still applies to sticky sessions when strategy uses gateway port."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        port_override=9999,
    )
    assert provider.get_proxy(sticky=False).port == 9999
    assert provider.get_proxy(sticky=True).port == 9999


def test_sticky_range_on_unsupported_strategy_or_no_sticky_respects_strict_mode(
    tmp_path: Path,
) -> None:
    """Test sticky_range raises UnsupportedParameterError when strict=True and warns when strict=False."""
    with pytest.raises(UnsupportedParameterError, match="sticky_range"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.IPROYAL,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            sticky_range=(1, 10),
        )

    with pytest.warns(UnsupportedParameterWarning, match="sticky_range"):
        lenient_provider = RotatingProxyProvider(
            provider_name=ProxyProviderName.IPROYAL,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            sticky_range=(1, 10),
            strict=False,
        )
    assert lenient_provider.sticky_range is None

    no_sticky_yaml = """
name: custom_rotating_only
supported_protocols: [http]
common:
  hosts: {default: gw.example.com}
  ports: {default: 8000}
  auth_format:
    target: username
    param_order: [user, country]
    main_params:
      user: {style: value_only}
pools:
  residential:
    supported_main_params: [country]
"""
    cfg_path = tmp_path / "custom_rotating_only.yaml"
    cfg_path.write_text(no_sticky_yaml, encoding="utf-8")

    with pytest.raises(UnsupportedParameterError, match="sticky_range"):
        RotatingProxyProvider.from_config(
            cfg_path,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            sticky_range=(1, 10),
        )

    with pytest.warns(UnsupportedParameterWarning, match="sticky_range"):
        lenient_custom = RotatingProxyProvider.from_config(
            cfg_path,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            sticky_range=(1, 10),
            strict=False,
        )
    assert lenient_custom.sticky_range is None


# ---------------------------------------------------------------------------
# NodeMaven Provider Tests
# ---------------------------------------------------------------------------


def test_nodemaven_residential_rotating_defaults_and_location() -> None:
    """Test NodeMaven residential rotating proxy formatting matching documentation."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    # Rotating without parameters
    proxy_default = provider.get_proxy(sticky=False)
    assert str(proxy_default) == "http://user1:passw1@gate.nodemaven.com:8080"
    assert proxy_default.host == "gate.nodemaven.com"
    assert proxy_default.port == 8080
    assert proxy_default.protocol == ProxyServerProtocol.HTTP

    # Rotating with country
    proxy_us = provider.get_proxy(sticky=False, country="US")
    assert str(proxy_us) == "http://user1-country-us:passw1@gate.nodemaven.com:8080"

    # Full location targeting (country, region, city, zip) matching documentation example:
    # USERNAME-country-us-region-california-city-los_angeles and -zip-90039
    proxy_full = provider.get_proxy(
        sticky=False,
        country="US",
        state="California",
        city="Los Angeles",
        zip_code="90039",
    )
    assert (
        str(proxy_full)
        == "http://user1-country-us-region-california-city-los_angeles-zip-90039:passw1@gate.nodemaven.com:8080"
    )


def test_nodemaven_residential_sticky_session_and_lifetime() -> None:
    """Test NodeMaven residential sticky proxy formats 8-char sid and composite ttl."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    # Without lifetime or default_lifetime, ttl is omitted
    proxy_default = provider.get_proxy(sticky=True, country="US")
    url_default = str(proxy_default)
    assert url_default.startswith("http://user1-country-us-sid-")
    assert url_default.endswith(":passw1@gate.nodemaven.com:8080")
    assert "-ttl-" not in url_default
    session_id = url_default.split("sid-")[1].split(":")[0]
    assert len(session_id) == 8

    # Custom duration 500s matching documentation example: "500 seconds becomes -ttl-8m20s"
    proxy_500s = provider.get_proxy(sticky=True, lifetime="500s", country="US")
    assert "-ttl-8m20s:passw1@gate.nodemaven.com:8080" in str(proxy_500s)

    # Custom duration 120 minutes -> 2h
    proxy_120m = provider.get_proxy(sticky=True, lifetime=120, country="US")
    assert "-ttl-2h:passw1@gate.nodemaven.com:8080" in str(proxy_120m)

    # Custom duration 3660s -> 1h1m
    proxy_3660s = provider.get_proxy(sticky=True, lifetime="3660s", country="US")
    assert "-ttl-1h1m:passw1@gate.nodemaven.com:8080" in str(proxy_3660s)


def test_nodemaven_mobile_rotating_and_targeting() -> None:
    """Test NodeMaven mobile pool includes -type-mobile parameter matching documentation."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
    )
    # Rotating without country
    proxy_rot_any = provider.get_proxy(sticky=False)
    assert (
        str(proxy_rot_any) == "http://user1-type-mobile:passw1@gate.nodemaven.com:8080"
    )

    # Rotating with country and region matching doc example: USERNAME-country-gb-region-england-type-mobile
    proxy_rot_gb = provider.get_proxy(sticky=False, country="GB", state="England")
    assert (
        str(proxy_rot_gb)
        == "http://user1-country-gb-region-england-type-mobile:passw1@gate.nodemaven.com:8080"
    )


def test_nodemaven_mobile_sticky_session_and_lifetime() -> None:
    """Test NodeMaven mobile sticky proxy preserves [type, sid, ttl] parameter order."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
    )
    proxy_sticky = provider.get_proxy(sticky=True, country="GB", lifetime="500s")
    url = str(proxy_sticky)
    assert url.startswith("http://user1-country-gb-type-mobile-sid-")
    assert url.endswith("-ttl-8m20s:passw1@gate.nodemaven.com:8080")
    session_id = url.split("sid-")[1].split("-ttl-")[0]
    assert len(session_id) == 8


def test_nodemaven_protocols_supported_and_unsupported() -> None:
    """Test NodeMaven supports HTTP (8080) and SOCKS5 (1080), but not HTTPS or SOCKS4."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    # HTTP
    proxy_http = provider.get_proxy(protocol=ProxyServerProtocol.HTTP, country="US")
    assert proxy_http.protocol == ProxyServerProtocol.HTTP
    assert proxy_http.port == 8080

    # SOCKS5
    proxy_socks5 = provider.get_proxy(protocol=ProxyServerProtocol.SOCKS5, country="US")
    assert proxy_socks5.protocol == ProxyServerProtocol.SOCKS5
    assert proxy_socks5.port == 1080
    assert str(proxy_socks5).startswith(
        "socks5h://user1-country-us:passw1@gate.nodemaven.com:1080"
    )

    # HTTPS is unsupported
    with pytest.raises(
        UnsupportedParameterError,
        match="Protocol 'https' is not supported by provider 'nodemaven'",
    ):
        provider.get_proxy(protocol=ProxyServerProtocol.HTTPS)

    # SOCKS4 is unsupported
    with pytest.raises(
        UnsupportedParameterError,
        match="Protocol 'socks4' is not supported by provider 'nodemaven'",
    ):
        provider.get_proxy(protocol=ProxyServerProtocol.SOCKS4)


def test_nodemaven_unsupported_pools_raise_unsupported_pool_error() -> None:
    """Test NodeMaven raises UnsupportedPoolError for datacenter and isp pools."""
    with pytest.raises(UnsupportedPoolError, match="datacenter"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.NODEMAVEN,
            proxy_pool=ProxyPoolType.DATACENTER,
            username="user1",
            password="passw1",
        )

    with pytest.raises(UnsupportedPoolError, match="isp"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.NODEMAVEN,
            proxy_pool=ProxyPoolType.ISP,
            username="user1",
            password="passw1",
        )


def test_nodemaven_unsupported_parameters_strict_vs_lenient() -> None:
    """Test NodeMaven strictly rejects unsupported asn and os, but ignores with warning in lenient mode."""
    provider_strict = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'asn' is not supported by provider 'nodemaven'",
    ):
        provider_strict.get_proxy(asn=12345)

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'os' is not supported by provider 'nodemaven'",
    ):
        provider_strict.get_proxy(os=OSType.WINDOWS)

    provider_lenient = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning, match="asn"):
        proxy_asn = provider_lenient.get_proxy(country="US", asn=12345)
    assert str(proxy_asn) == "http://user1-country-us:passw1@gate.nodemaven.com:8080"

    with pytest.warns(UnsupportedParameterWarning, match="os"):
        proxy_os = provider_lenient.get_proxy(country="US", os=OSType.WINDOWS)
    assert str(proxy_os) == "http://user1-country-us:passw1@gate.nodemaven.com:8080"


def test_nodemaven_host_and_port_override() -> None:
    """Test NodeMaven allows overriding host and port in supported ranges."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        host_override="custom-gate.nodemaven.com",
        port_override=32000,
    )
    proxy = provider.get_proxy(country="US")
    assert proxy.host == "custom-gate.nodemaven.com"
    assert proxy.port == 32000
    assert (
        str(proxy) == "http://user1-country-us:passw1@custom-gate.nodemaven.com:32000"
    )


def test_nodemaven_extra_params_order_and_validation() -> None:
    """Test NodeMaven extra params (isp, filter, speed) + ip_version, order, and restrictions."""
    res_provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy_res = res_provider.get_proxy(
        country="US",
        state="CA",
        city="Los Angeles",
        ip_version=4,
        sticky=True,
        lifetime="500s",
        extra_params={
            "isp": "Verizon",
            "filter": "medium",
            "speed": "fast",
        },
    )
    assert re.fullmatch(
        r"http://user1-country-us-region-california-city-los_angeles-isp-verizon-ipv4-true-sid-[A-Za-z0-9]{8}-ttl-8m20s-filter-medium-speed-fast:passw1@gate\.nodemaven\.com:8080",
        str(proxy_res),
    )

    mob_provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
    )
    proxy_mob = mob_provider.get_proxy(
        country="US",
        ip_version="ipv4",
        sticky=True,
        ip_lock=True,
        extra_params={"filter": "medium"},
    )
    assert re.fullmatch(
        r"http://user1-country-us-type-mobile-ipv4-true-sid-[A-Za-z0-9]{8}-filter-medium-norotate-true:passw1@gate\.nodemaven\.com:8080",
        str(proxy_mob),
    )

    with pytest.raises(UnsupportedParameterError):
        res_provider.get_proxy(country="GB", zip_code="SW1A")

    with pytest.raises(UnsupportedParameterError):
        res_provider.get_proxy(country="US", extra_params={"type": "mobile"})

    with pytest.raises(UnsupportedParameterError):
        res_provider.get_proxy(country="US", extra_params={"filter": "high"})

    with pytest.raises(UnsupportedParameterError):
        res_provider.get_proxy(country="US", extra_params={"speed": "slow"})


def test_evomi_residential_rotating_defaults() -> None:
    """Test Evomi residential rotating proxy with default settings."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy()
    assert str(proxy) == "http://user1:passw1@rp.evomi.com:1000"
    assert proxy.host == "rp.evomi.com"
    assert proxy.port == 1000
    assert proxy.protocol == ProxyServerProtocol.HTTP


@pytest.mark.parametrize(
    ("pool_type", "protocol", "expected_host", "expected_port"),
    [
        (ProxyPoolType.RESIDENTIAL, ProxyServerProtocol.HTTP, "rp.evomi.com", 1000),
        (
            ProxyPoolType.RESIDENTIAL,
            ProxyServerProtocol.HTTPS,
            "rp.evomi-proxy.com",
            1001,
        ),
        (ProxyPoolType.RESIDENTIAL, ProxyServerProtocol.SOCKS5, "rp.evomi.com", 1002),
        (ProxyPoolType.MOBILE, ProxyServerProtocol.HTTP, "mp.evomi.com", 3000),
        (ProxyPoolType.MOBILE, ProxyServerProtocol.HTTPS, "mp.evomi-proxy.com", 3001),
        (ProxyPoolType.MOBILE, ProxyServerProtocol.SOCKS5, "mp.evomi.com", 3002),
        (ProxyPoolType.DATACENTER, ProxyServerProtocol.HTTP, "dcp.evomi.com", 2000),
        (
            ProxyPoolType.DATACENTER,
            ProxyServerProtocol.HTTPS,
            "dcp.evomi-proxy.com",
            2001,
        ),
        (ProxyPoolType.DATACENTER, ProxyServerProtocol.SOCKS5, "dcp.evomi.com", 2002),
    ],
)
def test_evomi_protocols_and_ports(
    pool_type: ProxyPoolType,
    protocol: ProxyServerProtocol,
    expected_host: str,
    expected_port: int,
) -> None:
    """Test Evomi dispatches correct protocol-specific host and port across pools."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=pool_type,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(protocol=protocol)
    assert proxy.host == expected_host
    assert proxy.port == expected_port
    assert proxy.protocol == protocol


def test_evomi_residential_geo_and_expert_targeting() -> None:
    """Test Evomi residential proxy with full geo and expert settings."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(
        country="US",
        state="California",
        city="New York",
        zip_code="10001",
        asn=15169,
        os=OSType.WINDOWS,
    )
    expected_pwd = "passw1_country-US_region-california_city-new.york_zip-10001_asn-AS15169_device-windows"
    assert proxy.password == expected_pwd
    assert proxy.username == "user1"
    assert str(proxy) == f"http://user1:{expected_pwd}@rp.evomi.com:1000"


@pytest.mark.parametrize(
    ("os_input", "expected_device"),
    [
        (OSType.WINDOWS, "device-windows"),
        (OSType.MACOS, "device-apple"),
        (OSType.IOS, "device-apple"),
        (OSType.LINUX, "device-unix"),
        (OSType.ANDROID, "device-unix"),
    ],
)
def test_evomi_residential_os_device_mapping(
    os_input: OSType, expected_device: str
) -> None:
    """Test Evomi residential converts OSType to corresponding Evomi device fingerprint."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(country="US", os=os_input)
    assert f"_{expected_device}" in proxy.password


def test_evomi_residential_sticky_session_and_lifetime() -> None:
    """Test Evomi residential sticky session formats session ID and lifetime."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(
        sticky=True,
        lifetime=120,
        country="US",
    )
    url = str(proxy)
    assert url.startswith("http://user1:passw1_country-US_session-")
    assert url.endswith("_lifetime-120@rp.evomi.com:1000")
    # Verify session token length (8 chars)
    prefix = "http://user1:passw1_country-US_session-"
    suffix = "_lifetime-120@rp.evomi.com:1000"
    token = url[len(prefix) : -len(suffix)]
    assert len(token) == 8
    assert token.isalnum()


def test_evomi_mobile_pool_parameters() -> None:
    """Test Evomi mobile pool parameters formatting."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(
        country="US",
        state="New York",
        city="New York",
        sticky=True,
        lifetime=15,
    )
    url = str(proxy)
    assert url.startswith(
        "http://user1:passw1_country-US_region-new.york_city-new.york_session-"
    )
    assert url.endswith("_lifetime-15@mp.evomi.com:3000")
    assert proxy.host == "mp.evomi.com"
    assert proxy.port == 3000


def test_evomi_datacenter_pool_parameters() -> None:
    """Test Evomi datacenter pool parameters formatting."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(
        country="NL",
        sticky=True,
        lifetime=30,
    )
    url = str(proxy)
    assert url.startswith("http://user1:passw1_country-NL_session-")
    assert url.endswith("_lifetime-30@dcp.evomi.com:2000")
    assert proxy.host == "dcp.evomi.com"
    assert proxy.port == 2000


def test_evomi_unsupported_pool_raises_error() -> None:
    """Test Evomi raises UnsupportedPoolError for isp pool."""
    with pytest.raises(UnsupportedPoolError, match="isp"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.EVOMI,
            proxy_pool=ProxyPoolType.ISP,
            username="user1",
            password="passw1",
        )


def test_evomi_unsupported_parameters_strict_vs_lenient() -> None:
    """Test Evomi rejects unsupported params in strict mode, ignores in lenient mode."""
    # Datacenter pool does not support city, state, zip_code, asn, os
    dc_strict = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'city' is not supported by provider 'evomi'",
    ):
        dc_strict.get_proxy(country="US", city="New York")

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'state' is not supported by provider 'evomi'",
    ):
        dc_strict.get_proxy(country="US", state="California")

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'zip_code' is not supported by provider 'evomi'",
    ):
        dc_strict.get_proxy(country="US", zip_code="10001")

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'asn' is not supported by provider 'evomi'",
    ):
        dc_strict.get_proxy(country="US", asn=15169)

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'os' is not supported by provider 'evomi'",
    ):
        dc_strict.get_proxy(country="US", os=OSType.WINDOWS)

    # Mobile pool does not support zip_code, asn, os
    mobile_strict = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'zip_code' is not supported by provider 'evomi'",
    ):
        mobile_strict.get_proxy(country="US", zip_code="10001")

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'asn' is not supported by provider 'evomi'",
    ):
        mobile_strict.get_proxy(country="US", asn=15169)

    # Lenient mode ignores unsupported parameters with warnings
    dc_lenient = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning, match="city"):
        p_dc = dc_lenient.get_proxy(country="US", city="New York")
    assert str(p_dc) == "http://user1:passw1_country-US@dcp.evomi.com:2000"

    mobile_lenient = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning, match="zip_code"):
        p_mob = mobile_lenient.get_proxy(country="US", zip_code="10001")
    assert str(p_mob) == "http://user1:passw1_country-US@mp.evomi.com:3000"


def test_evomi_host_and_port_override() -> None:
    """Test Evomi allows overriding host and port."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        host_override="custom.evomi.com",
        port_override=9999,
    )
    proxy = provider.get_proxy(country="US")
    assert proxy.host == "custom.evomi.com"
    assert proxy.port == 9999
    assert str(proxy) == "http://user1:passw1_country-US@custom.evomi.com:9999"


def test_provider_instance_implements_proxy_provider_protocol() -> None:
    """Test RotatingProxyProvider satisfies runtime_checkable ProxyProviderProtocol."""
    provider: ProxyProviderProtocol = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert isinstance(provider, ProxyProviderProtocol)
    assert provider.protocol == ProxyServerProtocol.HTTP
    assert provider.lifetime is None
    assert dict(provider.extra_params) == {}
    assert provider.strict is True
    assert provider.is_custom_provider is False
    assert provider.provider_name == ProxyProviderName.IPROYAL
    assert provider.proxy_pool == ProxyPoolType.RESIDENTIAL
    assert "country" in provider.capabilities.main_params
    assert "region" in provider.capabilities.extra_params
    proxy = provider.get_proxy(
        sticky=True, ip_lock=True, extra_params={"streaming": "1"}
    )
    assert "_streaming-1_" in str(proxy)
    assert "_killswitch-1@" in str(proxy)


def test_get_proxy_and_init_keyword_only_enforcement() -> None:
    """Test that positional arguments beyond mandatory ones raise TypeError."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    with pytest.raises(TypeError):
        provider.get_proxy(ProxyServerProtocol.HTTP)  # type: ignore[misc]

    with pytest.raises(TypeError):
        RotatingProxyProvider(
            ProxyProviderName.IPROYAL,
            ProxyPoolType.RESIDENTIAL,
            "user1",
            "passw1",
            ProxyServerProtocol.HTTP,  # type: ignore[misc]
        )


@pytest.mark.parametrize(
    "protocol_input", [ProxyServerProtocol.SOCKS4, "socks4", "SOCKS4"]
)
def test_get_proxy_unsupported_socks4_raises_unsupported_parameter_error(
    protocol_input: object,
) -> None:
    """Test requesting SOCKS4 on provider without SOCKS4 support raises UnsupportedParameterError."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Protocol 'socks4' is not supported by provider 'iproyal'",
    ):
        provider.get_proxy(protocol=protocol_input)  # type: ignore[arg-type]


def test_get_proxy_returned_proxy_server_client_adapters() -> None:
    """Test returned ProxyServer works with prepare_for(), to_dict(), and to_json()."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(country="US")
    assert isinstance(proxy, ProxyServer)

    # requests adapter
    req_config = proxy.prepare_for("requests")
    assert "http" in req_config
    assert "https" in req_config
    assert req_config["http"].startswith(
        "http://user1:passw1_country-us@geo.iproyal.com:12321"
    )

    # playwright adapter
    pw_config = proxy.prepare_for("playwright")
    assert pw_config["server"] == "http://geo.iproyal.com:12321"
    assert pw_config["username"] == "user1"
    assert pw_config["password"] == "passw1_country-us"

    # serialization
    d = proxy.to_dict()
    assert d["host"] == "geo.iproyal.com"
    assert d["port"] == 12321
    assert d["protocol"] == ProxyServerProtocol.HTTP


@pytest.mark.parametrize(
    "provider_name",
    [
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
    ],
)
def test_init_all_supported_providers_as_string_literals(
    provider_name: ProviderNameInput,
) -> None:
    """Test RotatingProxyProvider initializes successfully with each string literal provider name."""
    provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert provider.provider_name.value == provider_name


def test_soax_residential_ip_lock_omits_lifetime() -> None:
    """Test SOAX residential sticky proxy formats -session-<id>-bind-node and omits lifetime when ip_lock=True."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=True, ip_lock=True, country="US")
    url = str(proxy)
    assert re.search(r"-session-[A-Za-z0-9]{8}-bind-node", url) is not None
    assert "rotate-timed" not in url
    assert url.startswith("http://network-res-country-us-session-")
    assert url.endswith("@proxy.soax.com:1337")


def test_nodemaven_residential_ip_lock_omits_lifetime() -> None:
    """Test NodeMaven residential sticky proxy formats -sid-<id>-norotate-true and omits lifetime when ip_lock=True."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=True, ip_lock=True, country="US")
    url = str(proxy)
    assert re.search(r"-sid-[A-Za-z0-9]{8}-norotate-true", url) is not None
    assert "-ttl-" not in url
    assert url.startswith("http://user1-country-us-sid-")
    assert url.endswith("@gate.nodemaven.com:8080")


def test_decodo_residential_ip_lock_with_lifetime() -> None:
    """Test Decodo residential sticky proxy formats -session_iplock-<id> and retains lifetime."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=True, ip_lock=True, country="US", lifetime=30)
    url = str(proxy)
    assert (
        re.search(r"-session_iplock-[A-Za-z0-9]{8}-sessionduration-30", url) is not None
    )
    assert url.startswith("http://user-user1-country-us-session_iplock-")
    assert url.endswith("@gate.decodo.com:7000")


def test_decodo_get_sticky_with_ip_lock() -> None:
    """Test convenience get_sticky method supports ip_lock parameter."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_sticky(ip_lock=True, country="US", lifetime=45)
    url = str(proxy)
    assert (
        re.search(r"-session_iplock-[A-Za-z0-9]{8}-sessionduration-45", url) is not None
    )


def test_oxylabs_residential_ip_lock_with_lifetime() -> None:
    """Test Oxylabs residential sticky proxy formats -sessid_oneip-<id> and retains lifetime."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=True, ip_lock=True, country="US", lifetime=20)
    url = str(proxy)
    assert re.search(r"-sessid_oneip-[A-Za-z0-9]{8}-sesstime-20", url) is not None
    assert url.startswith("http://customer-user1-cc-US-sessid_oneip-")
    assert url.endswith("@pr.oxylabs.io:7777")


def test_evomi_residential_ip_lock_omits_lifetime() -> None:
    """Test Evomi residential sticky proxy formats _lockedsession-<id> in password and omits lifetime."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=True, ip_lock=True, country="US")
    url = str(proxy)
    assert (
        re.search(r":passw1_country-US_lockedsession-[A-Za-z0-9]{8}@", url) is not None
    )
    assert "lifetime" not in url
    assert url.endswith("@rp.evomi.com:1000")


def test_iproyal_residential_ip_lock_with_lifetime() -> None:
    """Test IPRoyal residential sticky proxy formats session-<id>_killswitch-1 with lifetime when ip_lock=True."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(sticky=True, ip_lock=True, country="US", lifetime=120)
    url = str(proxy)
    assert (
        re.search(
            r":passw1_country-us_session-[A-Za-z0-9]{8}_killswitch-1_lifetime-2h@",
            url,
        )
        is not None
    )
    assert url.endswith("@geo.iproyal.com:12321")


def test_iproyal_get_sticky_with_ip_lock() -> None:
    """Test convenience get_sticky method on IPRoyal supports ip_lock parameter."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_sticky(ip_lock=True, country="US", lifetime=30)
    url = str(proxy)
    assert (
        re.search(
            r":passw1_country-us_session-[A-Za-z0-9]{8}_killswitch-1_lifetime-30m@",
            url,
        )
        is not None
    )
    assert url.endswith("@geo.iproyal.com:12321")


def test_iproyal_isp_and_forcerandom_extra_params() -> None:
    """Test IPRoyal formats compact lowercase isp and forcerandom-1 extra params."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(
        country="GB",
        city="Birmingham",
        extra_params={"isp": "Sky UK Limited", "forcerandom": "1"},
    )
    assert (
        str(proxy)
        == "http://user1:passw1_country-gb_city-birmingham_isp-skyuklimited_forcerandom-1@geo.iproyal.com:12321"
    )


@pytest.mark.parametrize("pool_type", [ProxyPoolType.MOBILE, ProxyPoolType.DATACENTER])
def test_iproyal_unsupported_pool_raises_unsupported_pool_error(
    pool_type: ProxyPoolType,
) -> None:
    """Test IPRoyal raises UnsupportedPoolError when initializing unsupported pools."""
    with pytest.raises(UnsupportedPoolError, match=pool_type.value):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.IPROYAL,
            proxy_pool=pool_type,
            username="user1",
            password="passw1",
        )


# ===========================================================================
# Byteful Provider Tests
# ===========================================================================


def test_byteful_residential_rotating_defaults_and_location() -> None:
    """Test Byteful residential rotating proxy formatting matching documentation."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    # Rotating without parameters
    proxy_default = provider.get_proxy(sticky=False)
    assert str(proxy_default) == "http://user1:passw1@residential.byteful.com:8000"
    assert proxy_default.host == "residential.byteful.com"
    assert proxy_default.port == 8000
    assert proxy_default.protocol == ProxyServerProtocol.HTTP

    # Rotating with country (GB -> c_gb)
    proxy_gb = provider.get_proxy(sticky=False, country="GB")
    assert str(proxy_gb) == "http://user1_c_gb:passw1@residential.byteful.com:8000"

    # Rotating with state (Florida -> state_florida)
    proxy_state = provider.get_proxy(sticky=False, country="US", state="Florida")
    assert (
        str(proxy_state)
        == "http://user1_c_us_state_florida:passw1@residential.byteful.com:8000"
    )

    # Rotating with multi-word state (New York -> state_new_york)
    proxy_ny_state = provider.get_proxy(sticky=False, country="US", state="New York")
    assert (
        str(proxy_ny_state)
        == "http://user1_c_us_state_new_york:passw1@residential.byteful.com:8000"
    )

    # Rotating with city (London -> city_london)
    proxy_city = provider.get_proxy(sticky=False, country="GB", city="London")
    assert (
        str(proxy_city)
        == "http://user1_c_gb_city_london:passw1@residential.byteful.com:8000"
    )

    # Rotating with multi-word city (Los Angeles -> city_los_angeles)
    proxy_la_city = provider.get_proxy(sticky=False, country="US", city="Los Angeles")
    assert (
        str(proxy_la_city)
        == "http://user1_c_us_city_los_angeles:passw1@residential.byteful.com:8000"
    )

    # Rotating with zip code (32808 -> zip_32808)
    proxy_zip = provider.get_proxy(sticky=False, country="US", zip_code="32808")
    assert (
        str(proxy_zip)
        == "http://user1_c_us_zip_32808:passw1@residential.byteful.com:8000"
    )

    # Rotating with ASN (AT&T 7018 -> asn_7018)
    proxy_asn = provider.get_proxy(sticky=False, country="US", asn=7018)
    assert (
        str(proxy_asn)
        == "http://user1_c_us_asn_7018:passw1@residential.byteful.com:8000"
    )

    # Rotating with OS (Windows -> os_windows)
    proxy_os = provider.get_proxy(sticky=False, os=OSType.WINDOWS)
    assert (
        str(proxy_os) == "http://user1_os_windows:passw1@residential.byteful.com:8000"
    )

    # Combined targeting (Charlotte, NC AT&T 7018 -> c_us_city_charlotte_asn_7018)
    proxy_combined = provider.get_proxy(
        sticky=False, country="US", city="Charlotte", asn=7018
    )
    assert (
        str(proxy_combined)
        == "http://user1_c_us_city_charlotte_asn_7018:passw1@residential.byteful.com:8000"
    )


def test_byteful_residential_sticky_session_and_lifetime() -> None:
    """Test Byteful residential sticky proxy formats 8-char session ID and TTL."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    # Without lifetime or default_lifetime, ttl is omitted
    proxy_default = provider.get_proxy(sticky=True, country="US")
    url_default = str(proxy_default)
    assert url_default.startswith("http://user1_c_us_s_")
    assert url_default.endswith(":passw1@residential.byteful.com:8000")
    assert "_ttl_" not in url_default
    session_id = url_default.split("_s_")[1].split(":")[0]
    assert len(session_id) == 8

    # Custom duration 30 minutes -> ttl_30m
    proxy_30m = provider.get_proxy(sticky=True, country="US", lifetime=30)
    assert "_ttl_30m:passw1@residential.byteful.com:8000" in str(proxy_30m)

    # Custom duration 120 minutes -> ttl_2h
    proxy_2h = provider.get_proxy(sticky=True, country="US", lifetime=120)
    assert "_ttl_2h:passw1@residential.byteful.com:8000" in str(proxy_2h)

    # Sub-minute remainder rounds up to minutes (90s -> ttl_2m), 24h -> ttl_1d
    proxy_90s = provider.get_proxy(sticky=True, country="US", lifetime="90s")
    assert "_ttl_2m:passw1@residential.byteful.com:8000" in str(proxy_90s)
    proxy_24h = provider.get_proxy(sticky=True, country="US", lifetime="24h")
    assert "_ttl_1d:passw1@residential.byteful.com:8000" in str(proxy_24h)

    # Combined sticky targeting matching documentation example
    # stevejobs_c_us_city_charlotte_asn_7018_s_h12kJsas129:apple123
    proxy_comb = provider.get_proxy(
        sticky=True,
        country="US",
        city="Charlotte",
        asn=7018,
        lifetime=30,
    )
    url_comb = str(proxy_comb)
    assert url_comb.startswith("http://user1_c_us_city_charlotte_asn_7018_s_")
    assert url_comb.endswith("_ttl_30m:passw1@residential.byteful.com:8000")


def test_byteful_mobile_rotating_and_sticky() -> None:
    """Test Byteful mobile pool uses mobile.byteful.com host and port 8000."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
    )
    # Rotating default
    proxy_rot = provider.get_proxy(sticky=False)
    assert str(proxy_rot) == "http://user1:passw1@mobile.byteful.com:8000"
    assert proxy_rot.host == "mobile.byteful.com"
    assert proxy_rot.port == 8000

    # Rotating with location and OS
    proxy_loc = provider.get_proxy(
        sticky=False, country="US", city="London", os=OSType.ANDROID
    )
    assert (
        str(proxy_loc)
        == "http://user1_c_us_city_london_os_android:passw1@mobile.byteful.com:8000"
    )

    # Sticky session with lifetime
    proxy_sticky = provider.get_proxy(sticky=True, country="US", lifetime=45)
    url_sticky = str(proxy_sticky)
    assert url_sticky.startswith("http://user1_c_us_s_")
    assert url_sticky.endswith("_ttl_45m:passw1@mobile.byteful.com:8000")
    assert proxy_sticky.host == "mobile.byteful.com"
    assert proxy_sticky.port == 8000


def test_byteful_protocols_supported_and_unsupported() -> None:
    """Test Byteful supports HTTP, HTTPS, and SOCKS5 on port 8000, rejects SOCKS4."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    # HTTP
    proxy_http = provider.get_proxy(protocol=ProxyServerProtocol.HTTP, country="US")
    assert proxy_http.protocol == ProxyServerProtocol.HTTP
    assert proxy_http.port == 8000
    assert str(proxy_http) == "http://user1_c_us:passw1@residential.byteful.com:8000"

    # HTTPS
    proxy_https = provider.get_proxy(protocol=ProxyServerProtocol.HTTPS, country="US")
    assert proxy_https.protocol == ProxyServerProtocol.HTTPS
    assert proxy_https.port == 8000
    assert str(proxy_https) == "https://user1_c_us:passw1@residential.byteful.com:8000"

    # SOCKS5
    proxy_socks5 = provider.get_proxy(protocol=ProxyServerProtocol.SOCKS5, country="US")
    assert proxy_socks5.protocol == ProxyServerProtocol.SOCKS5
    assert proxy_socks5.port == 8000
    assert (
        str(proxy_socks5) == "socks5h://user1_c_us:passw1@residential.byteful.com:8000"
    )

    # SOCKS4 is unsupported
    with pytest.raises(
        UnsupportedParameterError,
        match="Protocol 'socks4' is not supported by provider 'byteful'",
    ):
        provider.get_proxy(protocol=ProxyServerProtocol.SOCKS4)


def test_byteful_unsupported_pools_raise_unsupported_pool_error() -> None:
    """Test Byteful raises UnsupportedPoolError for datacenter and isp pools."""
    with pytest.raises(UnsupportedPoolError, match="datacenter"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.BYTEFUL,
            proxy_pool=ProxyPoolType.DATACENTER,
            username="user1",
            password="passw1",
        )

    with pytest.raises(UnsupportedPoolError, match="isp"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.BYTEFUL,
            proxy_pool=ProxyPoolType.ISP,
            username="user1",
            password="passw1",
        )


def test_byteful_state_and_os_validation_strict_vs_lenient() -> None:
    """Test Byteful strict parameter validation and lenient fallback with warning."""
    provider_strict = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    # State restricted to US
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'state' is only supported for countries: us",
    ):
        provider_strict.get_proxy(country="DE", state="Bayern")

    # OS restricted to windows, linux, android
    with pytest.raises(
        UnsupportedParameterError,
        match="Value 'macos' for parameter 'os' is not supported",
    ):
        provider_strict.get_proxy(os=OSType.MACOS)

    provider_lenient = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning, match="state"):
        proxy_state = provider_lenient.get_proxy(country="DE", state="Bayern")
    assert str(proxy_state) == "http://user1_c_de:passw1@residential.byteful.com:8000"

    with pytest.warns(UnsupportedParameterWarning, match="os"):
        proxy_os = provider_lenient.get_proxy(country="US", os=OSType.MACOS)
    assert str(proxy_os) == "http://user1_c_us:passw1@residential.byteful.com:8000"


def test_byteful_host_and_port_override() -> None:
    """Test Byteful allows overriding host and port upon initialization."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        host_override="custom.byteful.com",
        port_override=8888,
    )
    proxy = provider.get_proxy(sticky=False, country="US")
    assert str(proxy) == "http://user1_c_us:passw1@custom.byteful.com:8888"
    assert proxy.host == "custom.byteful.com"
    assert proxy.port == 8888


def test_webshare_rotation_flag_and_key_only_style() -> None:
    """Test Webshare rotation_flag renders as key_only 'rotate' in rotating mode and omits it in sticky mode."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    # Rotating mode (sticky=False): activates rotation_flag -> 'rotate'
    rot_proxy = provider.get_proxy(sticky=False, country="US")
    assert str(rot_proxy) == "http://user1-us-rotate:passw1@p.webshare.io:80"

    # Sticky mode (sticky=True): activates session, rotation_flag is omitted
    sticky_proxy = provider.get_proxy(sticky=True, country="US")
    url = str(sticky_proxy)
    assert "-rotate" not in url
    assert re.search(r"http://user1-us-[a-zA-Z0-9]+:passw1@p\.webshare\.io:80", url)


def test_soax_param_relations_rules() -> None:
    """Test SOAX session requirements and rotate_requests vs lifetime mutual exclusion."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    for extra in (
        {"onerror": "fail"},
        {"prefer": "lookalike"},
        {"rotate_requests": 10},
    ):
        with pytest.raises(UnsupportedParameterError, match="requires 'sticky'"):
            provider.get_proxy(sticky=False, extra_params=extra)

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameters 'rotate_requests' and 'lifetime' cannot be used together",
    ):
        provider.get_proxy(
            sticky=True, lifetime=10, extra_params={"rotate_requests": 50}
        )

    # Default network='res' should be present and not interfere with parameters when country is omitted
    proxy_ok = provider.get_proxy(
        sticky=True, extra_params={"onerror": "fail", "prefer": "lookalike"}
    )
    assert "network-res" in str(proxy_ok)
    assert "country-" not in str(proxy_ok)
    assert "onerror-fail" in str(proxy_ok)
    assert "prefer-lookalike" in str(proxy_ok)


def test_oxylabs_geohash_mutual_exclusions() -> None:
    """Test OxyLabs geohash and geohash_fallback conflict with geo params and each other."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        provider.get_proxy(country="US", extra_params={"geohash": "dr5ru"})

    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        provider.get_proxy(
            extra_params={"geohash": "dr5ru", "geohash_fallback": "2svd"}
        )

    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        provider.get_proxy(continent="NA", extra_params={"geohash_fallback": "2svd"})


def test_decodo_asn_geohash_and_isp_conflicts() -> None:
    """Test Decodo ASN/geohash/ISP targeting incompatibilities."""
    res = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        res.get_proxy(country="US", asn=12345)
    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        res.get_proxy(country="US", extra_params={"geohash": "dr5ru"})

    isp = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.ISP,
        username="u",
        password="p",
    )
    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        isp.get_proxy(country="US", state="California", city="Los Angeles")


def test_evomi_expert_and_protocol_relations() -> None:
    """Test Evomi protocol requirements, cache dependencies, and extended pool conflicts."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    with pytest.raises(UnsupportedParameterError, match="requires 'protocol:socks5'"):
        provider.get_proxy(protocol="http", extra_params={"http3": "1"})
    with pytest.raises(UnsupportedParameterError, match="requires 'protocol:socks5'"):
        provider.get_proxy(protocol="https", extra_params={"udp": "1"})

    socks_ok = provider.get_proxy(
        protocol="socks5", extra_params={"http3": "1", "udp": "1"}
    )
    assert "_http3-1_udp-1@" in str(socks_ok)

    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        provider.get_proxy(protocol="socks5", extra_params={"cache": "images"})
    with pytest.raises(UnsupportedParameterError, match="requires 'cache'"):
        provider.get_proxy(extra_params={"cacheduration": 30})
    with pytest.raises(UnsupportedParameterError, match="requires 'cache'"):
        provider.get_proxy(extra_params={"cacheignoreheader": "1"})

    cache_ok = provider.get_proxy(
        extra_params={"cache": "all", "cacheduration": 30, "cacheignoreheader": "1"}
    )
    assert "_cache-all_cacheduration-30_cacheignoreheader-1@" in str(cache_ok)

    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        provider.get_proxy(asn=15169, extra_params={"extended": "1"})
    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        provider.get_proxy(extra_params={"extended": "1", "fraudscore": 10})

    # Country and state remain compatible with extended
    ext_geo = provider.get_proxy(
        country="US", state="California", extra_params={"extended": "1"}
    )
    assert "_country-US_region-california_" in str(ext_geo)
    assert "_extended-1@" in str(ext_geo)


def test_dataimpulse_param_relations() -> None:
    """Test DataImpulse parameter dependencies and exclusions."""
    di = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    with pytest.raises(UnsupportedParameterError, match="requires 'country'"):
        di.get_proxy(asn=12345)
    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        di.get_proxy(country="US", extra_params={"nocr": "de"})
    with pytest.raises(UnsupportedParameterError, match="requires 'geohash'"):
        di.get_proxy(extra_params={"mingeopool": 50})
    with pytest.raises(UnsupportedParameterError, match="cannot be used together"):
        di.get_proxy(country="US", city="New York", extra_params={"geohash": "dr5ru"})

    di_geo_ok = di.get_proxy(
        country="US", asn=7922, extra_params={"geohash": "dr5ru", "mingeopool": 50}
    )
    assert "cr.us;asn.7922;geohash.dr5ru;mingeopool.50" in di_geo_ok.username


@pytest.mark.parametrize(
    ("attr_name", "invalid_value"),
    [
        ("provider_name", ProxyProviderName.OXYLABS),
        ("proxy_pool", ProxyPoolType.MOBILE),
        ("username", "other"),
        ("password", "other"),
        ("protocol", "socks5"),
        ("lifetime", 999),
        ("extra_params", {"country": "de"}),
        ("host_override", "evil.example.com"),
        ("port_override", 9999),
        ("sticky_range", (10, 20)),
        ("strict", False),
        ("is_custom_provider", True),
        ("capabilities", None),
    ],
)
def test_rotating_proxy_provider_public_attributes_are_read_only(
    attr_name: str,
    invalid_value: object,
) -> None:
    """Test that RotatingProxyProvider state attributes cannot be mutated after init."""
    provider = RotatingProxyProvider(
        provider_name="webshare",
        proxy_pool="residential",
        username="user1",
        password="passw1",
        protocol="http",
        lifetime="10m",
        host_override="custom.webshare.io",
        port_override=12345,
        sticky_range=100,
    )

    with pytest.raises(AttributeError):
        setattr(provider, attr_name, invalid_value)


def test_rotating_proxy_provider_read_only_properties_return_normalized_values() -> (
    None
):
    """Test read-only property getters return expected normalized values."""
    provider = RotatingProxyProvider(
        provider_name="webshare",
        proxy_pool="residential",
        username="user1",
        password="passw1",
        protocol="http",
        lifetime=15,
        host_override="custom.webshare.io",
        port_override=12345,
        sticky_range=50,
    )

    assert provider.provider_name == ProxyProviderName.WEBSHARE
    assert provider.proxy_pool == ProxyPoolType.RESIDENTIAL
    assert provider.username == "user1"
    assert provider.password == "passw1"
    assert provider.protocol == ProxyServerProtocol.HTTP
    assert provider.lifetime == timedelta(minutes=15)
    assert provider.host_override == "custom.webshare.io"
    assert provider.port_override == 12345
    assert provider.sticky_range == (1, 50)
    assert provider.strict is True
    assert provider.is_custom_provider is False


def test_rotating_proxy_provider_invalid_enums_raise_domain_exceptions() -> None:
    """Test invalid provider_name, proxy_pool, init protocol, and call protocol raise domain errors."""
    with pytest.raises(ValidationError, match="Unknown proxy provider"):
        RotatingProxyProvider(
            provider_name="unknown_provider",  # type: ignore[arg-type]
            proxy_pool="residential",
            username="u",
            password="p",
        )

    with pytest.raises(UnsupportedPoolError, match="Unknown proxy pool type"):
        RotatingProxyProvider(
            provider_name="iproyal",
            proxy_pool="unknown_pool",  # type: ignore[arg-type]
            username="u",
            password="p",
        )

    with pytest.raises(ValidationError, match="Invalid protocol"):
        RotatingProxyProvider(
            provider_name="iproyal",
            proxy_pool="residential",
            username="u",
            password="p",
            protocol="ftp",  # type: ignore[arg-type]
        )

    provider = RotatingProxyProvider(
        provider_name="iproyal",
        proxy_pool="residential",
        username="u",
        password="p",
    )
    with pytest.raises(ValidationError, match="Invalid protocol"):
        provider.get_proxy(protocol="ftp")  # type: ignore[arg-type]


def test_rotating_proxy_provider_extra_params_view_reset_and_whitespace_enums() -> None:
    """Test extra_params MappingProxyType view, None reset override, and enum normalization."""
    provider = RotatingProxyProvider(
        provider_name="  IPROYAL  ",  # type: ignore[arg-type]
        proxy_pool=" RESIDENTIAL ",  # type: ignore[arg-type]
        username="u",
        password="p",
        protocol=" HTTP ",  # type: ignore[arg-type]
        extra_params=MappingProxyType({"streaming": "1", "unused_none": None}),
    )

    assert provider.provider_name == ProxyProviderName.IPROYAL
    assert provider.proxy_pool == ProxyPoolType.RESIDENTIAL
    assert provider.protocol == ProxyServerProtocol.HTTP
    assert isinstance(provider.extra_params, MappingProxyType)
    assert provider.extra_params == {"streaming": "1"}
    with pytest.raises(TypeError):
        provider.extra_params["streaming"] = "0"  # type: ignore[index]

    assert "_streaming-1" in str(provider.get_proxy())
    proxy_reset = provider.get_proxy(extra_params={"streaming": None})
    assert "streaming" not in str(proxy_reset)


@pytest.mark.parametrize("invalid_port", [0, -1, 65536, True, "8080"])
def test_rotating_proxy_provider_invalid_port_raises_validation_error(
    invalid_port: object,
) -> None:
    """Test invalid port_override raises ValidationError."""
    with pytest.raises(ValidationError, match="Port must be"):
        RotatingProxyProvider(
            provider_name="iproyal",
            proxy_pool="residential",
            username="u",
            password="p",
            port_override=invalid_port,  # type: ignore[arg-type]
        )


def test_rotating_proxy_provider_credentials_and_repr_masking(tmp_path: Path) -> None:
    """Test YAML-aware optional credentials (SOAX), required credential errors, and __repr__."""
    # SOAX does not use 'user' in auth_format -> username can be omitted
    soax = RotatingProxyProvider(
        "soax",
        ProxyPoolType.RESIDENTIAL,
        password="package_key_1",
    )
    assert soax.username is None
    assert soax.password == "package_key_1"
    assert (
        str(soax.get_proxy()) == "http://network-res:package_key_1@proxy.soax.com:1337"
    )
    soax_repr = repr(soax)
    assert "package_key_1" not in soax_repr
    assert "password='***'" in soax_repr
    assert "provider_name='soax'" in soax_repr

    # Required username missing/empty/non-str raises ValidationError
    for bad_user in (None, "", "   ", 123):
        with pytest.raises(ValidationError, match="Username"):
            RotatingProxyProvider(
                "iproyal",
                "residential",
                username=bad_user,  # type: ignore[arg-type]
                password="p",
            )

    # Required password missing/empty/non-str raises ValidationError
    for bad_pass in (None, "", "   ", 123):
        with pytest.raises(ValidationError, match="Password"):
            RotatingProxyProvider(
                "iproyal",
                "residential",
                username="u",
                password=bad_pass,  # type: ignore[arg-type]
            )

    # Custom provider requiring username only (target: password, param_order: []) -> repr shows password=None
    yaml_content = """
name: no_pass_custom
supported_protocols: [http]
common:
  hosts: {default: whitelist.example.com}
  ports: {default: 8080}
  auth_format:
    target: password
    param_order: []
pools:
  residential:
    supported_main_params: []
"""
    cfg = tmp_path / "no_pass.yaml"
    cfg.write_text(yaml_content, encoding="utf-8")
    custom = RotatingProxyProvider.from_config(cfg, "residential", username="wl_user")
    assert custom.username == "wl_user"
    assert custom.password is None
    assert "password=None" in repr(custom)
    assert custom.capabilities.sticky_strategy is None
    assert custom.capabilities.supports_sticky is False
    assert custom.capabilities.supports_ip_lock is False


def test_from_config_reload_and_clear_config_cache(tmp_path: Path) -> None:
    """Test from_config(reload=True) and clear_config_cache() reload custom YAML."""
    config_file = tmp_path / "reloadable_custom.yaml"
    template = """
name: reloadable_custom
supported_protocols: [http]
common:
  hosts: {{default: {host}}}
  ports: {{default: 8888}}
  auth_format:
    target: password
    param_order: [country]
pools:
  residential:
    supported_main_params: [country]
"""
    config_file.write_text(template.format(host="first.example.com"), encoding="utf-8")

    p1 = RotatingProxyProvider.from_config(
        config_file,
        ProxyPoolType.RESIDENTIAL,
        "u",
        "p",
    )
    assert p1.get_proxy().host == "first.example.com"

    config_file.write_text(template.format(host="second.example.com"), encoding="utf-8")
    # Cached without reload=True
    p2 = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    assert p2.get_proxy().host == "first.example.com"

    # Bypass cache with reload=True
    p3 = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        reload=True,
    )
    assert p3.get_proxy().host == "second.example.com"

    # clear_config_cache() from prostor.config resets cache as well
    config_file.write_text(template.format(host="third.example.com"), encoding="utf-8")
    clear_config_cache()
    p4 = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    assert p4.get_proxy().host == "third.example.com"


def test_proxyseller_residential_rotating_defaults_and_location() -> None:
    """Test Proxy-Seller residential rotating proxy formatting matching documentation."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PROXYSELLER,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    # Rotating without parameters
    proxy_default = provider.get_proxy(sticky=False)
    assert str(proxy_default) == "http://user1:passw1@res.proxy-seller.com:10000"
    assert proxy_default.host == "res.proxy-seller.com"
    assert proxy_default.port == 10000
    assert proxy_default.protocol == ProxyServerProtocol.HTTP

    # Rotating with country (uppercase ISO alpha-2)
    proxy_us = provider.get_proxy(sticky=False, country="us")
    assert str(proxy_us) == "http://user1_c_US:passw1@res.proxy-seller.com:10000"

    # Rotating with city (hyphen + titlecase: 'new york' -> 'New-York')
    proxy_city = provider.get_proxy(sticky=False, country="US", city="new york")
    assert (
        str(proxy_city)
        == "http://user1_c_US_city_New-York:passw1@res.proxy-seller.com:10000"
    )

    # Rotating with underscored city ('los_angeles' -> 'Los-Angeles')
    proxy_la = provider.get_proxy(sticky=False, country="US", city="los_angeles")
    assert (
        str(proxy_la)
        == "http://user1_c_US_city_Los-Angeles:passw1@res.proxy-seller.com:10000"
    )

    # Rotating with country, sd, city, isp, asn, and zip_code in documented order
    proxy_full = provider.get_proxy(
        sticky=False,
        country="US",
        city="New York",
        zip_code="10001",
        asn=12271,
        extra_params={"sd": 1906, "isp": 51811},
    )
    assert (
        str(proxy_full)
        == "http://user1_c_US_sd_1906_city_New-York_isp_51811_asn_12271_zip_10001:passw1@res.proxy-seller.com:10000"
    )


def test_proxyseller_residential_extra_params_defaults_and_reset() -> None:
    """Test Proxy-Seller __init__ extra_params defaults, read-only view, and None reset."""
    provider = RotatingProxyProvider(
        provider_name="proxyseller",
        proxy_pool="residential",
        username="user1",
        password="passw1",
        extra_params={"sd": 1906, "isp": 51811},
    )
    assert isinstance(provider.extra_params, MappingProxyType)
    assert provider.extra_params == {"sd": 1906, "isp": 51811}

    proxy_default = provider.get_proxy(country="US")
    assert (
        str(proxy_default)
        == "http://user1_c_US_sd_1906_isp_51811:passw1@res.proxy-seller.com:10000"
    )

    proxy_reset = provider.get_proxy(country="US", extra_params={"sd": None})
    assert (
        str(proxy_reset)
        == "http://user1_c_US_isp_51811:passw1@res.proxy-seller.com:10000"
    )


def test_proxyseller_residential_sticky_session_and_lifetime() -> None:
    """Test Proxy-Seller sticky sessions format 8-char _s_ token and _ttl_ units."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PROXYSELLER,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert provider.capabilities.supports_sticky is True
    assert provider.capabilities.supports_ip_lock is False
    assert provider.capabilities.sticky_strategy == StickyStrategy.SESSION_ID

    # Sticky without lifetime omits _ttl_
    proxy_default = provider.get_proxy(sticky=True, country="US", city="New York")
    url_default = str(proxy_default)
    assert url_default.startswith("http://user1_c_US_city_New-York_s_")
    assert url_default.endswith(":passw1@res.proxy-seller.com:10000")
    assert "_ttl_" not in url_default
    session_id = url_default.split("_s_")[1].split(":")[0]
    assert len(session_id) == 8
    assert session_id.isalnum()

    # Sticky with seconds, minutes, hours, and timedelta via get_sticky
    proxy_30s = provider.get_sticky(lifetime="30s")
    assert "_s_" in str(proxy_30s)
    assert str(proxy_30s).endswith("_ttl_30s:passw1@res.proxy-seller.com:10000")

    proxy_15m = provider.get_sticky(lifetime=timedelta(minutes=15))
    assert str(proxy_15m).endswith("_ttl_15m:passw1@res.proxy-seller.com:10000")

    proxy_1h = provider.get_sticky(lifetime=60)
    assert str(proxy_1h).endswith("_ttl_1h:passw1@res.proxy-seller.com:10000")


def test_proxyseller_protocols_supported_and_unsupported() -> None:
    """Test Proxy-Seller supports HTTP and SOCKS5 on port 10000, rejects HTTPS and SOCKS4."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PROXYSELLER,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy_http = provider.get_proxy(protocol=ProxyServerProtocol.HTTP, country="US")
    assert proxy_http.protocol == ProxyServerProtocol.HTTP
    assert proxy_http.port == 10000
    assert str(proxy_http) == "http://user1_c_US:passw1@res.proxy-seller.com:10000"

    proxy_socks5 = provider.get_proxy(protocol=ProxyServerProtocol.SOCKS5, country="US")
    assert proxy_socks5.protocol == ProxyServerProtocol.SOCKS5
    assert proxy_socks5.port == 10000
    assert str(proxy_socks5) == "socks5h://user1_c_US:passw1@res.proxy-seller.com:10000"

    with pytest.raises(
        UnsupportedParameterError,
        match="Protocol 'https' is not supported by provider 'proxyseller'",
    ):
        provider.get_proxy(protocol=ProxyServerProtocol.HTTPS)

    with pytest.raises(
        UnsupportedParameterError,
        match="Protocol 'socks4' is not supported by provider 'proxyseller'",
    ):
        provider.get_proxy(protocol=ProxyServerProtocol.SOCKS4)


@pytest.mark.parametrize(
    "unsupported_pool",
    [ProxyPoolType.MOBILE, ProxyPoolType.DATACENTER, ProxyPoolType.ISP],
)
def test_proxyseller_unsupported_pools_raise_unsupported_pool_error(
    unsupported_pool: ProxyPoolType,
) -> None:
    """Test Proxy-Seller raises UnsupportedPoolError for pools other than residential."""
    with pytest.raises(UnsupportedPoolError, match=unsupported_pool.value):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.PROXYSELLER,
            proxy_pool=unsupported_pool,
            username="user1",
            password="passw1",
        )


def test_proxyseller_unsupported_parameters_strict_vs_lenient() -> None:
    """Test Proxy-Seller rejects unsupported state, os, ip_lock, and extra_params in strict mode."""
    provider_strict = RotatingProxyProvider(
        provider_name=ProxyProviderName.PROXYSELLER,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'state' is not supported by provider 'proxyseller'",
    ):
        provider_strict.get_proxy(country="US", state="NY")

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'os' is not supported by provider 'proxyseller'",
    ):
        provider_strict.get_proxy(os=OSType.WINDOWS)

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'ip_lock' is not supported by provider 'proxyseller'",
    ):
        provider_strict.get_proxy(sticky=True, ip_lock=True)

    with pytest.raises(
        UnsupportedParameterError,
        match=r"Extra parameter 'unknown' is not supported",
    ):
        provider_strict.get_proxy(extra_params={"unknown": "val"})

    provider_lenient = RotatingProxyProvider(
        provider_name=ProxyProviderName.PROXYSELLER,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning, match="state"):
        proxy_state = provider_lenient.get_proxy(country="US", state="NY")
    assert str(proxy_state) == "http://user1_c_US:passw1@res.proxy-seller.com:10000"

    with pytest.warns(UnsupportedParameterWarning, match="os"):
        proxy_os = provider_lenient.get_proxy(country="US", os=OSType.WINDOWS)
    assert str(proxy_os) == "http://user1_c_US:passw1@res.proxy-seller.com:10000"

    with pytest.warns(UnsupportedParameterWarning, match="ip_lock"):
        proxy_lock = provider_lenient.get_proxy(sticky=True, ip_lock=True)
    assert "_s_" in str(proxy_lock)

    with pytest.warns(UnsupportedParameterWarning, match="Extra parameter 'unknown'"):
        proxy_extra = provider_lenient.get_proxy(
            country="US", extra_params={"unknown": "val"}
        )
    assert str(proxy_extra) == "http://user1_c_US:passw1@res.proxy-seller.com:10000"


def test_proxyseller_host_and_port_override() -> None:
    """Test Proxy-Seller allows overriding regional gateway host and port."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PROXYSELLER,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        host_override="us.res.proxy-seller.com",
        port_override=10005,
    )
    proxy = provider.get_proxy(country="US")
    assert str(proxy) == "http://user1_c_US:passw1@us.res.proxy-seller.com:10005"
    assert proxy.host == "us.res.proxy-seller.com"
    assert proxy.port == 10005


# ---------------------------------------------------------------------------
# Continent & IP Version Cross-Provider Tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("provider_name", "pool_type", "continent_val", "expected_token"),
    [
        (ProxyProviderName.OXYLABS, ProxyPoolType.RESIDENTIAL, "af", "cn-AF"),
        (ProxyProviderName.OXYLABS, ProxyPoolType.RESIDENTIAL, "aFrIcA", "cn-AF"),
        (ProxyProviderName.OXYLABS, ProxyPoolType.MOBILE, Continent.NA, "cn-NA"),
        (ProxyProviderName.OXYLABS, ProxyPoolType.RESIDENTIAL, "Antarctica", "cn-AN"),
        (ProxyProviderName.DECODO, ProxyPoolType.RESIDENTIAL, "eu", "continent-eu"),
        (
            ProxyProviderName.DECODO,
            ProxyPoolType.MOBILE,
            "North America",
            "continent-na",
        ),
        (ProxyProviderName.EVOMI, ProxyPoolType.RESIDENTIAL, "af", "continent-africa"),
        (
            ProxyProviderName.EVOMI,
            ProxyPoolType.RESIDENTIAL,
            "aFrIcA",
            "continent-africa",
        ),
        (
            ProxyProviderName.EVOMI,
            ProxyPoolType.MOBILE,
            "North America",
            "continent-north.america",
        ),
        (
            ProxyProviderName.EVOMI,
            ProxyPoolType.DATACENTER,
            Continent.SOUTH_AMERICA,
            "continent-south.america",
        ),
        (ProxyProviderName.IPROYAL, ProxyPoolType.RESIDENTIAL, "af", "region-africa"),
        (
            ProxyProviderName.IPROYAL,
            ProxyPoolType.RESIDENTIAL,
            "aFrIcA",
            "region-africa",
        ),
        (ProxyProviderName.IPROYAL, ProxyPoolType.RESIDENTIAL, "EU", "region-europe"),
        (
            ProxyProviderName.IPROYAL,
            ProxyPoolType.RESIDENTIAL,
            "North America",
            "region-northamerica",
        ),
        (
            ProxyProviderName.IPROYAL,
            ProxyPoolType.RESIDENTIAL,
            Continent.SA,
            "region-southlatinamerica",
        ),
    ],
)
def test_get_proxy_continent_formats_correctly_across_providers(
    provider_name: ProxyProviderName,
    pool_type: ProxyPoolType,
    continent_val: Continent | str,
    expected_token: str,
) -> None:
    """Test continent parameter formats consistently across supported providers and pools."""
    provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=pool_type,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(continent=continent_val)
    assert expected_token in str(proxy)


def test_get_proxy_continent_case_insensitivity_identical_output() -> None:
    """Test lowercase code and mixed-case full name produce identical proxy URLs."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert str(provider.get_proxy(continent="af")) == str(
        provider.get_proxy(continent="aFrIcA")
    )


@pytest.mark.parametrize(
    ("provider_name", "pool_type", "ip_version_val", "expected_token"),
    [
        (ProxyProviderName.OXYLABS, ProxyPoolType.RESIDENTIAL, 4, "ipversion-4"),
        (ProxyProviderName.OXYLABS, ProxyPoolType.RESIDENTIAL, "ipv6", "ipversion-6"),
        (
            ProxyProviderName.OXYLABS,
            ProxyPoolType.RESIDENTIAL,
            IPVersion.IPV6,
            "ipversion-6",
        ),
        (ProxyProviderName.DECODO, ProxyPoolType.RESIDENTIAL, 4, "ipv-4"),
        (ProxyProviderName.DECODO, ProxyPoolType.RESIDENTIAL, "6", "ipv-6"),
        (ProxyProviderName.NODEMAVEN, ProxyPoolType.RESIDENTIAL, 4, "ipv4-true"),
        (
            ProxyProviderName.NODEMAVEN,
            ProxyPoolType.MOBILE,
            IPVersion.IPV4,
            "ipv4-true",
        ),
    ],
)
def test_get_proxy_ip_version_formats_correctly_across_providers(
    provider_name: ProxyProviderName,
    pool_type: ProxyPoolType,
    ip_version_val: IPVersion | int | str,
    expected_token: str,
) -> None:
    """Test ip_version parameter formats consistently across supported providers and pools."""
    provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=pool_type,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(ip_version=ip_version_val)
    assert expected_token in str(proxy)


def test_get_sticky_forwards_continent_and_ip_version() -> None:
    """Test get_sticky forwards continent and ip_version parameters."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_sticky(continent="Europe", ip_version=6)
    url = str(proxy)
    assert "cn-EU" in url
    assert "ipversion-6" in url
    assert "sessid-" in url


@pytest.mark.parametrize(
    ("provider_name", "pool_type", "kwargs", "match_pattern"),
    [
        (
            ProxyProviderName.PACKETSTREAM,
            ProxyPoolType.RESIDENTIAL,
            {"continent": "EU"},
            r"Parameter 'continent' is not supported",
        ),
        (
            ProxyProviderName.DECODO,
            ProxyPoolType.RESIDENTIAL,
            {"continent": "AN"},
            r"Value 'an' for parameter 'continent' is not supported",
        ),
        (
            ProxyProviderName.EVOMI,
            ProxyPoolType.RESIDENTIAL,
            {"continent": "Antarctica"},
            r"Value 'an' for parameter 'continent' is not supported",
        ),
        (
            ProxyProviderName.IPROYAL,
            ProxyPoolType.RESIDENTIAL,
            {"continent": "AS"},
            r"Value 'as' for parameter 'continent' is not supported",
        ),
        (
            ProxyProviderName.IPROYAL,
            ProxyPoolType.RESIDENTIAL,
            {"continent": "OC"},
            r"Value 'oc' for parameter 'continent' is not supported",
        ),
        (
            ProxyProviderName.IPROYAL,
            ProxyPoolType.RESIDENTIAL,
            {"continent": "AN"},
            r"Value 'an' for parameter 'continent' is not supported",
        ),
        (
            ProxyProviderName.IPROYAL,
            ProxyPoolType.RESIDENTIAL,
            {"continent": "EU", "extra_params": {"region": "middleeast"}},
            r"Parameters 'continent' and 'region' cannot be used together",
        ),
        (
            ProxyProviderName.NODEMAVEN,
            ProxyPoolType.RESIDENTIAL,
            {"ip_version": 6},
            r"Value '6' for parameter 'ip_version' is not supported",
        ),
        (
            ProxyProviderName.OXYLABS,
            ProxyPoolType.MOBILE,
            {"ip_version": 4},
            r"Parameter 'ip_version' is not supported",
        ),
        (
            ProxyProviderName.PACKETSTREAM,
            ProxyPoolType.RESIDENTIAL,
            {"ip_version": 4},
            r"Parameter 'ip_version' is not supported",
        ),
    ],
)
def test_continent_and_ip_version_unsupported_strict_vs_lenient(
    provider_name: ProxyProviderName,
    pool_type: ProxyPoolType,
    kwargs: dict[str, object],
    match_pattern: str,
) -> None:
    """Test unsupported continent/ip_version values and conflicts under strict=True and strict=False."""
    strict_provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=pool_type,
        username="user1",
        password="passw1",
        strict=True,
    )
    with pytest.raises(UnsupportedParameterError, match=match_pattern):
        strict_provider.get_proxy(**kwargs)  # type: ignore[arg-type]

    lenient_provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=pool_type,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning):
        proxy = lenient_provider.get_proxy(**kwargs)  # type: ignore[arg-type]
    assert proxy.host


def test_iproyal_extra_region_remains_supported() -> None:
    """Test IPRoyal extra_params.region continues working for non-continent macroregions."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(extra_params={"region": "asiapacific"})
    assert str(proxy) == "http://user1:passw1_region-asiapacific@geo.iproyal.com:12321"


def test_kv_prefix_deduplication_only_applies_to_credentials() -> None:
    """Test KV value starting with '<key><kv_sep>' keeps its prefix for non-credential parameters."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(
        country="US",
        extra_params={"isp": "isp-telecom"},
    )
    assert proxy.password == "passw1_country-US_isp-isp-telecom"


def test_remote_dns_defaults_to_true_for_socks5_and_false_for_http() -> None:
    """Test remote_dns defaults to True for SOCKS5 and is always False for HTTP/HTTPS."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert provider.remote_dns is True

    socks5_proxy = provider.get_proxy(protocol=ProxyServerProtocol.SOCKS5, country="US")
    assert socks5_proxy.remote_dns is True
    assert str(socks5_proxy).startswith("socks5h://")

    http_proxy = provider.get_proxy(protocol=ProxyServerProtocol.HTTP, country="US")
    assert http_proxy.remote_dns is False
    assert str(http_proxy).startswith("http://")

    https_proxy = provider.get_proxy(protocol=ProxyServerProtocol.HTTPS, country="US")
    assert https_proxy.remote_dns is False
    assert str(https_proxy).startswith("https://")


def test_remote_dns_provider_init_and_per_call_override() -> None:
    """Test remote_dns can be configured on provider init and overridden in get_proxy/get_sticky."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        protocol=ProxyServerProtocol.SOCKS5,
        remote_dns=False,
    )
    assert provider.remote_dns is False

    default_proxy = provider.get_proxy(country="US")
    assert default_proxy.remote_dns is False
    assert str(default_proxy).startswith("socks5://")

    overridden_proxy = provider.get_proxy(country="US", remote_dns=True)
    assert overridden_proxy.remote_dns is True
    assert str(overridden_proxy).startswith("socks5h://")

    sticky_default = provider.get_sticky(country="US")
    assert sticky_default.remote_dns is False
    assert str(sticky_default).startswith("socks5://")

    sticky_overridden = provider.get_sticky(country="US", remote_dns=True)
    assert sticky_overridden.remote_dns is True
    assert str(sticky_overridden).startswith("socks5h://")


def test_remote_dns_invalid_type_raises_validation_error() -> None:
    """Test non-boolean remote_dns raises ValidationError on init and get_proxy."""
    with pytest.raises(ValidationError, match="remote_dns"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.BYTEFUL,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            remote_dns="yes",  # type: ignore[arg-type]
        )

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        protocol=ProxyServerProtocol.SOCKS5,
    )
    with pytest.raises(ValidationError, match="remote_dns"):
        provider.get_proxy(country="US", remote_dns="no")  # type: ignore[arg-type]


# ===========================================================================
# FloppyData Provider Tests
# ===========================================================================


def test_floppydata_residential_rotating_defaults_and_location() -> None:
    """Test FloppyData residential rotating formatting, user- prefix deduplication, and geo options."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    # Default rotating omits country, session, and rotation tokens
    proxy_default = provider.get_proxy(sticky=False)
    assert (
        str(proxy_default)
        == "http://user-user1-type-residential:passw1@geo.g-w.info:10080"
    )
    assert proxy_default.host == "geo.g-w.info"
    assert proxy_default.port == 10080
    assert proxy_default.protocol == ProxyServerProtocol.HTTP
    assert proxy_default.extra_params == {"type": "residential"}

    # Already prefixed username ('user-user1') is not double-prefixed
    provider_prefixed = RotatingProxyProvider(
        provider_name="floppydata",
        proxy_pool="residential",
        username="user-user1",
        password="passw1",
    )
    assert (
        str(provider_prefixed.get_proxy(country="us"))
        == "http://user-user1-type-residential-country-US:passw1@geo.g-w.info:10080"
    )

    # State uses short code uppercase (works globally, e.g. US and DE)
    proxy_us_state = provider.get_proxy(country="US", state="California", asn="AS15169")
    assert (
        str(proxy_us_state)
        == "http://user-user1-type-residential-country-US-state-CA-asn-15169:passw1@geo.g-w.info:10080"
    )

    proxy_de_state = provider.get_proxy(country="DE", state="BY")
    assert (
        str(proxy_de_state)
        == "http://user-user1-type-residential-country-DE-state-BY:passw1@geo.g-w.info:10080"
    )

    # City uses underscore + Title Case ('new york' -> 'New_York', 'los_angeles' -> 'Los_Angeles')
    proxy_city_ny = provider.get_proxy(country="US", city="new york")
    assert (
        str(proxy_city_ny)
        == "http://user-user1-type-residential-country-US-city-New_York:passw1@geo.g-w.info:10080"
    )

    proxy_city_la = provider.get_proxy(country="US", city="los_angeles", asn=7018)
    assert (
        str(proxy_city_la)
        == "http://user-user1-type-residential-country-US-city-Los_Angeles-asn-7018:passw1@geo.g-w.info:10080"
    )


def test_floppydata_sticky_session_and_lifetime() -> None:
    """Test FloppyData sticky sessions format 8-char session token and rotation-<minutes>."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert provider.capabilities.supports_sticky is True
    assert provider.capabilities.supports_ip_lock is True
    assert provider.capabilities.sticky_strategy == StickyStrategy.SESSION_ID
    assert provider.capabilities.supports_lifetime is True
    assert provider.capabilities.min_lifetime == timedelta(minutes=1)
    assert provider.capabilities.max_lifetime == timedelta(minutes=60)

    # Sticky without lifetime omits rotation-
    proxy_default = provider.get_proxy(sticky=True, country="US", city="New York")
    url_default = str(proxy_default)
    assert url_default.startswith(
        "http://user-user1-type-residential-country-US-city-New_York-session-"
    )
    assert url_default.endswith(":passw1@geo.g-w.info:10080")
    assert "rotation-" not in url_default
    session_id = url_default.split("-session-")[1].split(":")[0]
    assert len(session_id) == 8
    assert session_id.isalnum()

    # Sticky with explicit lifetimes (15m, timedelta 30m, 60m)
    proxy_15m = provider.get_sticky(country="US", lifetime="15m")
    assert "-session-" in str(proxy_15m)
    assert str(proxy_15m).endswith("-rotation-15:passw1@geo.g-w.info:10080")

    proxy_30m = provider.get_sticky(country="US", lifetime=timedelta(minutes=30))
    assert str(proxy_30m).endswith("-rotation-30:passw1@geo.g-w.info:10080")

    proxy_60m = provider.get_sticky(country="US", lifetime=60)
    assert str(proxy_60m).endswith("-rotation-60:passw1@geo.g-w.info:10080")


def test_floppydata_protocols_and_ports() -> None:
    """Test FloppyData supports HTTP (10080), HTTPS (10443), and SOCKS5 (10800), rejects SOCKS4."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy_http = provider.get_proxy(protocol=ProxyServerProtocol.HTTP, country="US")
    assert proxy_http.port == 10080
    assert (
        str(proxy_http)
        == "http://user-user1-type-residential-country-US:passw1@geo.g-w.info:10080"
    )

    proxy_https = provider.get_proxy(protocol=ProxyServerProtocol.HTTPS, country="US")
    assert proxy_https.port == 10443
    assert (
        str(proxy_https)
        == "https://user-user1-type-residential-country-US:passw1@geo.g-w.info:10443"
    )

    proxy_socks5h = provider.get_proxy(
        protocol=ProxyServerProtocol.SOCKS5, country="US"
    )
    assert proxy_socks5h.port == 10800
    assert proxy_socks5h.remote_dns is True
    assert (
        str(proxy_socks5h)
        == "socks5h://user-user1-type-residential-country-US:passw1@geo.g-w.info:10800"
    )

    proxy_socks5 = provider.get_proxy(
        protocol=ProxyServerProtocol.SOCKS5, country="US", remote_dns=False
    )
    assert (
        str(proxy_socks5)
        == "socks5://user-user1-type-residential-country-US:passw1@geo.g-w.info:10800"
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Protocol 'socks4' is not supported by provider 'floppydata'",
    ):
        provider.get_proxy(protocol=ProxyServerProtocol.SOCKS4)


def test_floppydata_mobile_and_datacenter_pools() -> None:
    """Test FloppyData mobile and datacenter pool parameter support and ISP rejection."""
    mobile = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.MOBILE,
        username="user1",
        password="passw1",
    )
    proxy_mob = mobile.get_proxy(
        protocol=ProxyServerProtocol.SOCKS5,
        country="US",
        state="NY",
        asn=7018,
        extra_params={"udp": "1"},
    )
    assert (
        str(proxy_mob)
        == "socks5h://user-user1-type-mobile-country-US-state-NY-asn-7018-udp-1:passw1@geo.g-w.info:10800"
    )

    dc_strict = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
        strict=True,
    )
    proxy_dc = dc_strict.get_sticky(country="US", city="New York", lifetime="10m")
    assert str(proxy_dc).startswith(
        "http://user-user1-type-datacenter-country-US-city-New_York-session-"
    )
    assert str(proxy_dc).endswith("-rotation-10:passw1@geo.g-w.info:10080")

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'state' is not supported by provider 'floppydata' for pool 'datacenter'",
    ):
        dc_strict.get_proxy(country="US", state="CA")

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'asn' is not supported by provider 'floppydata' for pool 'datacenter'",
    ):
        dc_strict.get_proxy(country="US", asn=15169)

    with pytest.raises(
        UnsupportedParameterError,
        match=r"Extra parameter 'udp' is not supported",
    ):
        dc_strict.get_proxy(
            protocol=ProxyServerProtocol.SOCKS5, country="US", extra_params={"udp": "1"}
        )

    dc_lenient = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning, match="Extra parameter 'udp'"):
        proxy_dc_lenient = dc_lenient.get_proxy(
            protocol=ProxyServerProtocol.SOCKS5, country="US", extra_params={"udp": "1"}
        )
    assert "udp-" not in str(proxy_dc_lenient)

    with pytest.raises(UnsupportedPoolError, match="isp"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.FLOPPYDATA,
            proxy_pool=ProxyPoolType.ISP,
            username="user1",
            password="passw1",
        )


def test_floppydata_param_relations_and_extra_params() -> None:
    """Test FloppyData state+city mutual exclusion, udp SOCKS5 requirement, and extra_params validation."""
    provider_strict = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    # state and city cannot be combined
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameters 'state' and 'city' cannot be used together",
    ):
        provider_strict.get_proxy(country="US", state="NY", city="New York")

    # udp requires protocol:socks5
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'udp' requires 'protocol:socks5' to be active",
    ):
        provider_strict.get_proxy(country="US", extra_params={"udp": "1"})

    proxy_udp = provider_strict.get_proxy(
        protocol=ProxyServerProtocol.SOCKS5, country="US", extra_params={"udp": "1"}
    )
    assert (
        str(proxy_udp)
        == "socks5h://user-user1-type-residential-country-US-udp-1:passw1@geo.g-w.info:10800"
    )

    # Invalid extra_params allowed_values and unknown extra_params
    with pytest.raises(
        UnsupportedParameterError,
        match=r"Value '.*' for parameter 'udp' is not supported",
    ):
        provider_strict.get_proxy(
            protocol=ProxyServerProtocol.SOCKS5, extra_params={"udp": "0"}
        )

    with pytest.raises(
        UnsupportedParameterError,
        match=r"Value '.*' for parameter 'type' is not supported",
    ):
        provider_strict.get_proxy(extra_params={"type": "mobile"})

    with pytest.raises(
        UnsupportedParameterError,
        match=r"Extra parameter 'unknown' is not supported",
    ):
        provider_strict.get_proxy(extra_params={"unknown": "val"})

    # Lenient mode warns and retains relations violations
    provider_lenient = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameters 'state' and 'city' cannot be used together",
    ):
        proxy_both = provider_lenient.get_proxy(
            country="US", state="NY", city="New York"
        )
    assert "-state-NY-city-New_York:" in str(proxy_both)

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameter 'udp' requires 'protocol:socks5' to be active",
    ):
        proxy_udp_http = provider_lenient.get_proxy(
            country="US", extra_params={"udp": "1"}
        )
    assert "-udp-1" in str(proxy_udp_http)


def test_floppydata_unsupported_parameters_and_overrides() -> None:
    """Test FloppyData unsupported parameters (strict vs lenient) and host/port overrides."""
    provider_strict = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'continent' is not supported by provider 'floppydata'",
    ):
        provider_strict.get_proxy(continent="NA")

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'zip_code' is not supported by provider 'floppydata'",
    ):
        provider_strict.get_proxy(country="US", zip_code="10001")

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'os' is not supported by provider 'floppydata'",
    ):
        provider_strict.get_proxy(os=OSType.WINDOWS)

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'ip_version' is not supported by provider 'floppydata'",
    ):
        provider_strict.get_proxy(ip_version=4)

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'sticky_range' is not supported by provider 'floppydata'",
    ):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.FLOPPYDATA,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            sticky_range=(1, 100),
        )

    provider_lenient = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
        host_override="custom.geo.g-w.info",
        port_override=12080,
    )
    with pytest.warns(UnsupportedParameterWarning, match="zip_code"):
        proxy = provider_lenient.get_proxy(country="US", zip_code="10001")
    assert (
        str(proxy)
        == "http://user-user1-type-residential-country-US:passw1@custom.geo.g-w.info:12080"
    )


def test_floppydata_ip_lock_and_lifetime_conflict() -> None:
    """Test FloppyData ip_lock formats -rotation-0 and is incompatible with lifetime."""
    provider_strict = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    proxy_locked = provider_strict.get_sticky(ip_lock=True, country="US")
    url_locked = str(proxy_locked)
    assert proxy_locked.ip_lock is True
    assert (
        re.search(
            r"^http://user-user1-type-residential-country-US-session-[A-Za-z0-9]{8}-rotation-0:passw1@geo\.g-w\.info:10080$",
            url_locked,
        )
        is not None
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameters 'lifetime' and 'ip_lock' cannot be used together",
    ):
        provider_strict.get_proxy(
            sticky=True, ip_lock=True, lifetime="15m", country="US"
        )

    provider_lenient = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameters 'lifetime' and 'ip_lock' cannot be used together",
    ):
        proxy_warned = provider_lenient.get_proxy(
            sticky=True, ip_lock=True, lifetime="15m", country="US"
        )
    assert (
        re.search(
            r"-type-datacenter-country-US-session-[A-Za-z0-9]{8}-rotation-0-rotation-15:",
            str(proxy_warned),
        )
        is not None
    )


@pytest.mark.parametrize(
    ("city_input", "expected_wire_city"),
    [
        ("California", "californiacity"),
        ("Delaware", "delawarecity"),
        ("Kansas", "kansascity"),
        ("New York", "newyorkcity"),
        ("Oklahoma", "oklahomacity"),
        ("Oregon", "oregoncity"),
        ("Washington", "washingtoncity"),
        ("Wyoming", "wyomingcity"),
        ("new york", "newyorkcity"),
        ("new_york", "newyorkcity"),
        ("new-york", "newyorkcity"),
        ("newyork", "newyorkcity"),
        ("New York City", "newyorkcity"),
        ("newyorkcity", "newyorkcity"),
    ],
)
def test_iproyal_us_homonymous_cities_append_city_suffix(
    city_input: str, expected_wire_city: str
) -> None:
    """Test IPRoyal appends 'city' suffix for US cities sharing names with states."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(country="US", city=city_input)
    assert f"_country-us_city-{expected_wire_city}" in proxy.password
    assert proxy.city == city_input.strip()


@pytest.mark.parametrize(
    ("country_input", "city_input", "expected_wire_city"),
    [
        ("US", "Los Angeles", "losangeles"),
        ("GB", "Washington", "washington"),
        ("CA", "Delaware", "delaware"),
        ("United States", "New York", "newyorkcity"),
        ("USA", "Oklahoma", "oklahomacity"),
    ],
)
def test_iproyal_city_suffix_applies_only_for_us_country(
    country_input: str, city_input: str, expected_wire_city: str
) -> None:
    """Test IPRoyal applies city suffix only when country resolves to US."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(country=country_input, city=city_input)
    assert f"_city-{expected_wire_city}" in proxy.password


def test_iproyal_us_state_and_homonymous_city_combined() -> None:
    """Test IPRoyal distinguishes state and homonymous city when both are specified."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy(country="US", state="NY", city="New York")
    assert (
        str(proxy)
        == "http://user1:passw1_country-us_state-newyork_city-newyorkcity@geo.iproyal.com:12321"
    )
