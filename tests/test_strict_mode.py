"""Comprehensive tests verifying strict vs. lenient validation behavior."""

import pytest
from prostor import (
    OSType,
    ProxyPoolType,
    ProxyProviderName,
    ProxyServerProtocol,
    RotatingProxyProvider,
    UnsupportedParameterError,
    UnsupportedParameterWarning,
)


def test_strict_property_and_defaults() -> None:
    """Test RotatingProxyProvider strict property defaults to True and respects initialization flag."""
    default_provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert default_provider.strict is True

    strict_provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    assert strict_provider.strict is True

    lenient_provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )
    assert lenient_provider.strict is False


@pytest.mark.parametrize(
    ("provider_name", "pool_type", "unsupported_kwargs", "expected_param"),
    [
        (
            ProxyProviderName.OXYLABS,
            ProxyPoolType.MOBILE,
            {"country": "US", "zip_code": "10001"},
            "zip_code",
        ),
        (
            ProxyProviderName.OXYLABS,
            ProxyPoolType.MOBILE,
            {"country": "US", "os": OSType.WINDOWS},
            "os",
        ),
        (
            ProxyProviderName.WEBSHARE,
            ProxyPoolType.DATACENTER,
            {"country": "US", "city": "New York"},
            "city",
        ),
        (
            ProxyProviderName.WEBSHARE,
            ProxyPoolType.DATACENTER,
            {"country": "US", "asn": 12345},
            "asn",
        ),
        (
            ProxyProviderName.PACKETSTREAM,
            ProxyPoolType.RESIDENTIAL,
            {"country": "US", "state": "California"},
            "state",
        ),
    ],
)
def test_unsupported_optional_params_strict_raises_unsupported_parameter_error(
    provider_name: ProxyProviderName,
    pool_type: ProxyPoolType,
    unsupported_kwargs: dict[str, object],
    expected_param: str,
) -> None:
    """Test get_proxy in strict mode raises UnsupportedParameterError on unsupported parameters."""
    provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=pool_type,
        username="user1",
        password="passw1",
        strict=True,
    )

    with pytest.raises(
        UnsupportedParameterError,
        match=f"Parameter '{expected_param}' is not supported by provider '{provider_name.value}'",
    ):
        provider.get_proxy(**unsupported_kwargs)


@pytest.mark.parametrize(
    ("provider_name", "pool_type", "unsupported_kwargs", "expected_param"),
    [
        (
            ProxyProviderName.OXYLABS,
            ProxyPoolType.MOBILE,
            {"country": "US", "zip_code": "10001"},
            "zip_code",
        ),
        (
            ProxyProviderName.OXYLABS,
            ProxyPoolType.MOBILE,
            {"country": "US", "os": OSType.WINDOWS},
            "os",
        ),
        (
            ProxyProviderName.WEBSHARE,
            ProxyPoolType.DATACENTER,
            {"country": "US", "city": "New York"},
            "city",
        ),
        (
            ProxyProviderName.WEBSHARE,
            ProxyPoolType.DATACENTER,
            {"country": "US", "asn": 12345},
            "asn",
        ),
        (
            ProxyProviderName.PACKETSTREAM,
            ProxyPoolType.RESIDENTIAL,
            {"country": "US", "state": "California"},
            "state",
        ),
    ],
)
def test_unsupported_optional_params_lenient_warns_and_omits_parameter(
    provider_name: ProxyProviderName,
    pool_type: ProxyPoolType,
    unsupported_kwargs: dict[str, object],
    expected_param: str,
) -> None:
    """Test get_proxy in lenient mode emits UnsupportedParameterWarning and generates valid URL."""
    provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=pool_type,
        username="user1",
        password="passw1",
        strict=False,
    )

    with pytest.warns(
        UnsupportedParameterWarning,
        match=f"Parameter '{expected_param}' is not supported by provider '{provider_name.value}'",
    ):
        proxy = provider.get_proxy(**unsupported_kwargs)

    assert str(proxy).startswith("http")
    assert expected_param not in str(proxy)


def test_strict_override_hierarchy_get_proxy() -> None:
    """Test per-call strict override takes precedence over instance setting in get_proxy."""
    # 1. Instance is strict=True, call overrides with strict=False -> warns and succeeds
    strict_provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
        strict=True,
    )
    with pytest.warns(UnsupportedParameterWarning, match="city"):
        proxy = strict_provider.get_proxy(country="US", city="Chicago", strict=False)
    assert "chicago" not in str(proxy)

    # 2. Instance is strict=False, call overrides with strict=True -> raises error
    lenient_provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'city' is not supported by provider 'webshare'",
    ):
        lenient_provider.get_proxy(country="US", city="Chicago", strict=True)


def test_strict_override_hierarchy_get_sticky() -> None:
    """Test per-call strict override takes precedence in get_sticky convenience method."""
    strict_provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    # Webshare residential does not support custom lifetime
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'lifetime' is not supported by provider 'webshare'",
    ):
        strict_provider.get_sticky(country="US", lifetime=120)

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameter 'lifetime' is not supported by provider 'webshare'",
    ):
        proxy = strict_provider.get_sticky(country="US", lifetime=120, strict=False)
    assert str(proxy).startswith("http://user1-us-")


def test_lifetime_unsupported_strict_raises_vs_lenient_warns() -> None:
    """Test custom lifetime on provider without lifetime support raises when strict and warns when lenient."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'lifetime' is not supported by provider 'packetstream'",
    ):
        provider.get_proxy(sticky=True, lifetime=30)

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Default session duration will be used",
    ):
        proxy = provider.get_proxy(sticky=True, lifetime=30, strict=False)

    assert "session-" in str(proxy)
    assert "lifetime" not in str(proxy)


def test_conditional_allowed_countries_strict_raises_vs_lenient_warns() -> None:
    """Test allowed_countries constraint violation raises in strict mode and warns in lenient mode."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    # IPRoyal only supports state targeting for US
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'state' is only supported for countries: us",
    ):
        provider.get_proxy(country="DE", state="Bayern", strict=True)

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameter 'state' is only supported for countries: us",
    ):
        proxy = provider.get_proxy(country="DE", state="Bayern", strict=False)

    assert "country-de" in str(proxy)
    assert "state" not in str(proxy)
    assert "bayern" not in str(proxy)


def test_conditional_allowed_values_strict_raises_vs_lenient_warns() -> None:
    """Test allowed_values constraint violation raises in strict mode and warns in lenient mode."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    # Byteful residential only allows windows, linux, android
    with pytest.raises(
        UnsupportedParameterError,
        match="Value 'macos' for parameter 'os' is not supported by provider 'byteful'",
    ):
        provider.get_proxy(country="US", os="macos", strict=True)

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Value 'macos' for parameter 'os' is not supported by provider 'byteful'",
    ):
        proxy = provider.get_proxy(country="US", os="macos", strict=False)

    assert "c_us" in str(proxy)
    assert "os_macos" not in str(proxy)


def test_mandatory_parameters_always_raise_even_if_lenient() -> None:
    """Test mandatory parameters (protocol, sticky, country) always raise error even with strict=False."""
    # 1. Unsupported protocol
    webshare = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Protocol 'https' is not supported by provider 'webshare'",
    ):
        webshare.get_proxy(protocol=ProxyServerProtocol.HTTPS, strict=False)


def test_extra_params_unsupported_strict_raises_vs_lenient_warns() -> None:
    """Test passing unsupported extra parameter raises in strict mode and warns in lenient mode."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Extra parameter 'unknown_extra' is not supported by provider 'iproyal'",
    ):
        provider.get_proxy(
            country="US", extra_params={"unknown_extra": "value"}, strict=True
        )

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Extra parameter 'unknown_extra' is not supported by provider 'iproyal'",
    ):
        proxy = provider.get_proxy(
            country="US", extra_params={"unknown_extra": "value"}, strict=False
        )

    assert "country-us" in str(proxy)
    assert "unknown_extra" not in str(proxy)


def test_extra_params_allowed_values_strict_raises_vs_lenient_warns() -> None:
    """Test allowed_values violation for extra param raises in strict mode and warns in lenient mode."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Value 'invalid_network' for parameter 'network' is not supported by provider 'soax'",
    ):
        provider.get_proxy(
            country="US", extra_params={"network": "invalid_network"}, strict=True
        )

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Value 'invalid_network' for parameter 'network' is not supported by provider 'soax'",
    ):
        proxy = provider.get_proxy(
            country="US", extra_params={"network": "invalid_network"}, strict=False
        )

    assert "country-us" in str(proxy)
    # When invalid in lenient mode, it falls back to the default configured value ('res')
    assert "network-res" in str(proxy)
    assert "invalid_network" not in str(proxy)


def test_extra_params_provider_init_and_get_proxy_merging() -> None:
    """Test extra_params set at initialization merge and override correctly in get_proxy and get_sticky."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        extra_params={"streaming": "1", "region": "europe"},
    )

    # 1. Inherits init extra_params
    proxy1 = provider.get_proxy(country="US")
    assert "region-europe" in str(proxy1)
    assert "streaming-1" in str(proxy1)

    # 2. Overrides and adds new extra_params in get_proxy
    proxy2 = provider.get_proxy(
        country="US", extra_params={"region": "asiapacific", "isp": "verizon"}
    )
    assert "region-asiapacific" in str(proxy2)
    assert "isp-verizon" in str(proxy2)
    assert "region-europe" not in str(proxy2)

    # 3. get_sticky also merges extra_params
    sticky_proxy = provider.get_sticky(
        country="US", extra_params={"skipipslist": "list1"}
    )
    assert "region-europe" in str(sticky_proxy)
    assert "skipipslist-list1" in str(sticky_proxy)


def test_supported_main_and_extra_params_properties() -> None:
    """Test capabilities main_params and extra_params on RotatingProxyProvider."""
    provider_dataimpulse = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert provider_dataimpulse.capabilities.main_params == frozenset(
        {"country", "state", "city", "zip_code", "asn", "lifetime"}
    )
    assert provider_dataimpulse.capabilities.extra_params == frozenset(
        {
            "nocr",
            "nostate",
            "nocity",
            "nozip",
            "noasn",
            "anon",
            "geohash",
            "mingeopool",
        }
    )

    provider_byteful = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert provider_byteful.capabilities.main_params == frozenset(
        {"country", "state", "city", "zip_code", "asn", "os", "lifetime"}
    )
    assert provider_byteful.capabilities.extra_params == frozenset({"smartpath"})
