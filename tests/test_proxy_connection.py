"""Tests for ProxyServer and GeneratedProxy integration, URL construction, security, and metadata."""

from datetime import timedelta
from types import MappingProxyType

import attrs.exceptions
import pycountry
import pytest
from prostor import (
    Continent,
    GeneratedProxy,
    IPVersion,
    OSType,
    ProxyPoolType,
    ProxyProviderName,
    ProxyProviderProtocol,
    ProxyServer,
    ProxyServerProtocol,
    RotatingProxyProvider,
    UnsupportedParameterWarning,
)


def test_proxy_server_url_property_constructs_valid_url() -> None:
    """Test url property formats complete URL string."""
    conn = ProxyServer(
        protocol=ProxyServerProtocol.HTTP,
        host="geo.iproyal.com",
        port=12321,
        username="user1",
        password="pass1_country-us",
    )
    expected = "http://user1:pass1_country-us@geo.iproyal.com:12321"
    assert conn.url == expected


def test_proxy_server_str_returns_complete_url() -> None:
    """Test __str__ returns the full URL string."""
    conn = ProxyServer(
        protocol=ProxyServerProtocol.SOCKS5,
        host="gw.dataimpulse.com",
        port=824,
        username="user1__cr.us",
        password="secret_password",
    )
    assert str(conn) == "socks5://user1__cr.us:secret_password@gw.dataimpulse.com:824"


def test_proxy_server_repr_masks_password_for_security() -> None:
    """Test __repr__ masks password to prevent leakage in logs."""
    conn = ProxyServer(
        protocol=ProxyServerProtocol.HTTP,
        host="p.webshare.io",
        port=80,
        username="user1-rotate",
        password="super_sensitive_password",
    )
    repr_str = repr(conn)
    assert "super_sensitive_password" not in repr_str
    assert "password='***'" in repr_str


def test_proxy_server_attributes_accessible() -> None:
    """Test all connection attributes are accessible directly."""
    conn = ProxyServer(
        protocol=ProxyServerProtocol.HTTPS,
        host="custom.host.com",
        port=8080,
        username="my_user",
        password="my_pass",
    )
    assert conn.protocol == ProxyServerProtocol.HTTPS
    assert conn.host == "custom.host.com"
    assert conn.port == 8080
    assert conn.username == "my_user"
    assert conn.password == "my_pass"


def test_proxy_server_prepare_for_requests_and_playwright() -> None:
    """Test third-party client preparation methods via prepare_for()."""
    conn = ProxyServer(
        protocol=ProxyServerProtocol.HTTP,
        host="proxy.example.com",
        port=8080,
        username="user",
        password="pass",
    )
    req_dict = conn.prepare_for("requests")
    assert req_dict == {
        "http": "http://user:pass@proxy.example.com:8080",
        "https": "http://user:pass@proxy.example.com:8080",
    }

    pw_dict = conn.prepare_for("playwright")
    assert pw_dict == {
        "server": "http://proxy.example.com:8080",
        "username": "user",
        "password": "pass",
    }


def test_generated_proxy_inherits_proxy_server_behavior_and_masks_password() -> None:
    """Test GeneratedProxy is a ProxyServer subclass with full URL, adapter, and repr support."""
    proxy = GeneratedProxy(
        host="pr.oxylabs.io",
        port=7777,
        protocol=ProxyServerProtocol.HTTP,
        username="customer-user1-cc-US-sessid_oneip-abc123-sesstime-20",
        password="super_secret_password",
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        base_username="user1",
        base_password="super_secret_base_password",
        sticky=True,
        ip_lock=True,
        lifetime=timedelta(minutes=20),
        session_id="abc123",
        country=pycountry.countries.get(alpha_2="US"),
    )

    assert isinstance(proxy, ProxyServer)
    assert isinstance(proxy, GeneratedProxy)
    assert (
        str(proxy)
        == "http://customer-user1-cc-US-sessid_oneip-abc123-sesstime-20:super_secret_password@pr.oxylabs.io:7777"
    )
    assert proxy.prepare_for("requests")["http"] == str(proxy)
    assert proxy.base_username == "user1"
    assert proxy.base_password == "super_secret_base_password"
    assert "super_secret_password" not in repr(proxy)
    assert "super_secret_base_password" not in repr(proxy)
    assert "password='***'" in repr(proxy)
    assert "base_password='***'" in repr(proxy)

    evolved = proxy.with_host("custom.oxylabs.io")
    assert isinstance(evolved, GeneratedProxy)
    assert evolved.host == "custom.oxylabs.io"
    assert evolved.country == proxy.country
    assert evolved.ip_lock is True


def test_generated_proxy_is_immutable_including_extra_params() -> None:
    """Test GeneratedProxy attributes and extra_params mapping are immutable."""
    raw_extra = {"streaming": "1"}
    proxy = GeneratedProxy(
        host="geo.iproyal.com",
        port=12321,
        username="user1",
        password="pass1",
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        extra_params=raw_extra,
    )

    raw_extra["streaming"] = "0"
    assert isinstance(proxy.extra_params, MappingProxyType)
    assert dict(proxy.extra_params) == {"streaming": "1"}

    with pytest.raises(attrs.exceptions.FrozenInstanceError):
        proxy.city = "Miami"  # type: ignore[misc]

    with pytest.raises(TypeError):
        proxy.extra_params["streaming"] = "0"  # type: ignore[index]


def test_generated_proxy_equality_and_hashing_match_connection_fields_only() -> None:
    """Test GeneratedProxy compares and hashes strictly by ProxyServer connection fields."""
    conn_kwargs = {
        "host": "geo.iproyal.com",
        "port": 12321,
        "protocol": ProxyServerProtocol.HTTP,
        "username": "user1",
        "password": "passw1_country-us",
    }
    base = ProxyServer(**conn_kwargs)
    gen_a = GeneratedProxy(
        **conn_kwargs,
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        country=pycountry.countries.get(alpha_2="US"),
        sticky=False,
    )
    gen_b = GeneratedProxy(
        **conn_kwargs,
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.ISP,
        country=pycountry.countries.get(alpha_2="DE"),
        sticky=True,
        session_id="different",
    )
    gen_diff_port = GeneratedProxy(
        host="geo.iproyal.com",
        port=12322,
        protocol=ProxyServerProtocol.HTTP,
        username="user1",
        password="passw1_country-us",
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
    )

    assert gen_a == gen_b
    assert gen_a == base
    assert base == gen_a
    assert hash(gen_a) == hash(gen_b) == hash(base)
    assert len({base, gen_a, gen_b}) == 1
    assert gen_a != gen_diff_port
    assert (gen_a == "http://user1:passw1_country-us@geo.iproyal.com:12321") is False


def test_provider_get_proxy_and_get_sticky_expose_full_applied_metadata() -> None:
    """Test RotatingProxyProvider returns GeneratedProxy with normalized applied metadata."""
    provider: ProxyProviderProtocol = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    assert isinstance(provider, ProxyProviderProtocol)

    proxy = provider.get_sticky(
        ip_lock=True,
        country="US",
        state="NY",
        city="New York",
        lifetime="20m",
    )

    assert isinstance(proxy, GeneratedProxy)
    assert isinstance(proxy, ProxyServer)
    assert proxy.provider_name == ProxyProviderName.OXYLABS
    assert proxy.proxy_pool == ProxyPoolType.RESIDENTIAL
    assert proxy.base_username == "user1"
    assert proxy.base_password == "passw1"
    assert proxy.sticky is True
    assert proxy.ip_lock is True
    assert proxy.lifetime == timedelta(seconds=1200)
    assert proxy.session_id is not None
    assert f"-sessid_oneip-{proxy.session_id}-" in (proxy.username or "")
    assert proxy.country == pycountry.countries.get(alpha_2="US")
    assert proxy.state == pycountry.subdivisions.get(code="US-NY")
    assert proxy.city == "New York"
    assert proxy.continent is None
    assert proxy.zip_code is None
    assert proxy.asn is None
    assert proxy.os is None
    assert proxy.ip_version is None
    assert dict(proxy.extra_params) == {}


def test_provider_get_proxy_exposes_continent_zip_asn_os_ip_version() -> None:
    """Test GeneratedProxy records continent, zip_code, asn, os, and ip_version metadata."""
    dataimpulse = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    di_proxy = dataimpulse.get_proxy(
        country="US",
        zip_code="10001",
        asn=15169,
    )
    assert di_proxy.zip_code == "10001"
    assert di_proxy.asn == 15169
    assert di_proxy.sticky is False
    assert di_proxy.session_id is None

    byteful = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    bf_proxy = byteful.get_proxy(country="US", os="windows")
    assert bf_proxy.os == OSType.WINDOWS

    nodemaven = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    nm_proxy = nodemaven.get_proxy(country="US", ip_version=4)
    assert nm_proxy.ip_version == IPVersion.IPV4

    decodo = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    decodo_proxy = decodo.get_proxy(continent="europe")
    assert decodo_proxy.continent == Continent.EU
    assert decodo_proxy.country is None


def test_generated_proxy_session_id_across_sticky_strategies() -> None:
    """Test session_id metadata for numeric_session_id and port_range sticky strategies."""
    webshare = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        sticky_range=(10, 20),
    )
    ws_proxy = webshare.get_sticky(country="US")
    assert ws_proxy.sticky is True
    assert ws_proxy.session_id is not None
    assert ws_proxy.session_id.isdigit()
    assert 10 <= int(ws_proxy.session_id) <= 20
    assert ws_proxy.username == f"user1-us-{ws_proxy.session_id}"

    oxylabs_dc = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
    )
    dc_proxy = oxylabs_dc.get_sticky(country="US")
    assert dc_proxy.sticky is True
    assert dc_proxy.session_id is None
    assert 8001 <= dc_proxy.port <= 63000


def test_generated_proxy_lenient_mode_reflects_only_applied_params() -> None:
    """Test strict=False drops unsupported params from GeneratedProxy metadata."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )

    with pytest.warns(UnsupportedParameterWarning):
        proxy = provider.get_sticky(
            ip_lock=True,
            lifetime="15m",
            country="US",
            state="NY",
            city="New York",
            os="linux",
            extra_params={"unsupported_key": "val"},
        )

    assert proxy.country == pycountry.countries.get(alpha_2="US")
    assert proxy.sticky is True
    assert proxy.ip_lock is False
    assert proxy.lifetime is None
    assert proxy.state is None
    assert proxy.city is None
    assert proxy.os is None
    assert dict(proxy.extra_params) == {}


def test_generated_proxy_lenient_mode_keeps_out_of_range_lifetime_when_applied() -> (
    None
):
    """Test strict=False keeps supported lifetime in metadata when applied as-is."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )

    with pytest.warns(UnsupportedParameterWarning):
        proxy = provider.get_sticky(lifetime="8d")

    assert proxy.lifetime == timedelta(days=8)


def test_generated_proxy_includes_yaml_defaults_and_excludes_false_key_only() -> None:
    """Test YAML defaults appear in extra_params while False key_only flags are omitted."""
    soax = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.MOBILE,
        username=None,
        password="passw1",
    )
    soax_proxy = soax.get_proxy(country="US")
    assert soax_proxy.base_username is None
    assert soax_proxy.base_password == "passw1"
    assert dict(soax_proxy.extra_params) == {"network": "mob"}

    byteful = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    bf_false = byteful.get_proxy(
        country="US",
        extra_params={"smartpath": False},
    )
    assert dict(bf_false.extra_params) == {}
    assert "smartpath" not in (bf_false.username or "")

    bf_true = byteful.get_proxy(
        country="US",
        extra_params={"smartpath": True},
    )
    assert dict(bf_true.extra_params) == {"smartpath": True}
    assert "_smartpath" in (bf_true.username or "")
