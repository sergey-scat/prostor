"""Tests for configuration loading and validation."""

import concurrent.futures
from datetime import timedelta
from pathlib import Path

import attrs.exceptions
import pytest
from prostor.config import (
    clear_config_cache,
    load_custom_provider_config,
    load_provider_config,
    resolve_pool_config,
)
from prostor.enums import (
    ProxyPoolType,
    ProxyProviderName,
    ProxyServerProtocol,
)
from prostor.exceptions import (
    ConfigurationError,
    UnsupportedPoolError,
)
from prostor.models import (
    AuthTarget,
    IpLockConfig,
    PoolConfig,
    StickyStrategy,
)
from pytest_mock import MockerFixture

SAMPLE_YAML_CONTENT = """
name: custom_iproyal
supported_protocols: [http, https, socks5]
common:
  hosts:
    default: geo.iproyal.com
  ports:
    default: 12321
  auth_format:
    target: password
    base_separator: "_"
    separator: "_"
    default_style: kv
    kv_separator: "-"
    param_order: [country, state, city, session, lifetime]
    main_params:
      country:
        style: kv
        converters: [lowercase]
      lifetime:
        style: kv
        converters: [raw]
  rotation:
    sticky:
      strategy: session_id
      param_name: session
      id_length: 8
pools:
  residential:
    supported_main_params: [country, state, city, lifetime]
  datacenter:
    hosts:
      default: dc.iproyal.com
    supported_main_params: [country]
"""


@pytest.fixture(autouse=True)
def _reset_cache() -> None:
    """Ensure cache is clean before and after each test."""
    clear_config_cache()
    yield
    clear_config_cache()


def test_load_config_valid_custom_file_success(tmp_path: Path) -> None:
    """Test loading a valid provider config from a custom YAML file."""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(SAMPLE_YAML_CONTENT, encoding="utf-8")

    config = load_custom_provider_config(config_file)

    assert config.name == "custom_iproyal"
    assert config.supported_protocols == (
        ProxyServerProtocol.HTTP,
        ProxyServerProtocol.HTTPS,
        ProxyServerProtocol.SOCKS5,
    )
    assert config.common.hosts == {"default": "geo.iproyal.com"}
    assert config.common.ports == {"default": 12321}
    assert config.common.auth_format is not None
    assert config.common.auth_format.target == AuthTarget.PASSWORD
    assert ProxyPoolType.RESIDENTIAL in config.pools
    assert ProxyPoolType.DATACENTER in config.pools


def test_load_config_missing_file_raises_configuration_error(tmp_path: Path) -> None:
    """Test loading a non-existent config file raises ConfigurationError."""
    missing_file = tmp_path / "non_existent.yaml"

    with pytest.raises(ConfigurationError, match="Specification file not found"):
        load_custom_provider_config(missing_file)


def test_load_config_invalid_yaml_raises_configuration_error(tmp_path: Path) -> None:
    """Test loading invalid YAML content raises ConfigurationError."""
    invalid_file = tmp_path / "invalid.yaml"
    invalid_file.write_text("name: [unclosed list", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="Failed to parse or validate"):
        load_custom_provider_config(invalid_file)


def test_load_config_invalid_schema_types_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test loading YAML with mismatched schema types raises ConfigurationError."""
    bad_schema = tmp_path / "bad.yaml"
    bad_schema.write_text(
        "name: custom_iproyal\nsupported_protocols: invalid_not_a_list\ncommon: {}\npools: {}\n",
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="Failed to parse or validate"):
        load_custom_provider_config(bad_schema)


def test_resolve_pool_config_residential_inherits_common(tmp_path: Path) -> None:
    """Test that resolving residential pool correctly inherits common settings."""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(SAMPLE_YAML_CONTENT, encoding="utf-8")
    config = load_custom_provider_config(config_file)

    resolved = resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)

    assert resolved.hosts == {"default": "geo.iproyal.com"}
    assert resolved.ports == {"default": 12321}
    assert resolved.auth_format.target == AuthTarget.PASSWORD
    assert resolved.rotation.sticky is not None
    assert resolved.rotation.sticky.strategy == StickyStrategy.SESSION_ID
    assert "country" in resolved.supported_params
    assert "city" in resolved.supported_params


def test_resolve_pool_config_datacenter_overrides_host(tmp_path: Path) -> None:
    """Test that datacenter pool overrides common host."""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(SAMPLE_YAML_CONTENT, encoding="utf-8")
    config = load_custom_provider_config(config_file)

    resolved = resolve_pool_config(config, ProxyPoolType.DATACENTER)

    assert resolved.hosts == {"default": "dc.iproyal.com"}
    assert resolved.ports == {"default": 12321}
    assert "country" in resolved.supported_params
    assert "city" not in resolved.supported_params


def test_resolve_pool_config_unsupported_pool_raises_unsupported_pool_error(
    tmp_path: Path,
) -> None:
    """Test resolving an unconfigured pool raises UnsupportedPoolError."""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(SAMPLE_YAML_CONTENT, encoding="utf-8")
    config = load_custom_provider_config(config_file)

    with pytest.raises(UnsupportedPoolError, match="Pool 'mobile' is not supported"):
        resolve_pool_config(config, ProxyPoolType.MOBILE)


def test_load_config_cache_reuses_instance(tmp_path: Path) -> None:
    """Test that consecutive load calls return the cached object instance."""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(SAMPLE_YAML_CONTENT, encoding="utf-8")

    instance1 = load_custom_provider_config(config_file)
    instance2 = load_custom_provider_config(config_file)

    assert instance1 is instance2


def test_resolve_pool_config_cache_reuses_instance(tmp_path: Path) -> None:
    """Test that resolving the same pool multiple times reuses the cached ResolvedPoolConfig."""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(SAMPLE_YAML_CONTENT, encoding="utf-8")

    config = load_custom_provider_config(config_file)
    res1 = resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)
    res2 = resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)

    assert res1 is res2


def test_load_config_cache_normalizes_relative_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that relative and absolute paths to the same file share the same cache entry."""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(SAMPLE_YAML_CONTENT, encoding="utf-8")

    monkeypatch.chdir(tmp_path)

    instance_relative = load_custom_provider_config(Path("./custom_iproyal.yaml"))
    instance_direct = load_custom_provider_config(Path("custom_iproyal.yaml"))
    instance_absolute = load_custom_provider_config(config_file)

    assert instance_relative is instance_absolute
    assert instance_direct is instance_absolute


@pytest.mark.parametrize(
    "provider_name",
    [
        ProxyProviderName.IPROYAL,
        ProxyProviderName.BYTEFUL,
        ProxyProviderName.DATAIMPULSE,
        ProxyProviderName.WEBSHARE,
        ProxyProviderName.OXYLABS,
        ProxyProviderName.PACKETSTREAM,
        ProxyProviderName.DECODO,
        ProxyProviderName.SOAX,
        ProxyProviderName.EVOMI,
        ProxyProviderName.FLOPPYDATA,
        ProxyProviderName.NODEMAVEN,
        ProxyProviderName.PROXYSELLER,
    ],
)
def test_load_provider_config_bundled_assets_all_valid(
    provider_name: ProxyProviderName,
) -> None:
    """Test that all default bundled provider YAML files parse and validate cleanly."""
    config = load_provider_config(provider_name)
    assert config.name == provider_name
    assert len(config.supported_protocols) > 0
    assert len(config.pools) > 0


def test_load_provider_config_oxylabs_isp_pool_resolved() -> None:
    """Test OxyLabs bundled config resolves ISP pool with correct host, ports, and parameters."""
    config = load_provider_config(ProxyProviderName.OXYLABS)
    assert ProxyPoolType.ISP in config.pools

    resolved = resolve_pool_config(config, ProxyPoolType.ISP)
    assert resolved.hosts == {"default": "isp.oxylabs.io"}
    assert resolved.ports == {"default": 8000}
    assert resolved.auth_format.main_params["user"].key == "user"
    assert resolved.rotation.sticky is not None
    assert resolved.rotation.sticky.strategy == StickyStrategy.PORT_RANGE
    assert resolved.rotation.sticky.min_port == 8001
    assert resolved.rotation.sticky.max_port == 63000
    assert resolved.supported_params == frozenset({"country"})


def test_load_provider_config_floppydata_pools_resolved() -> None:
    """Test FloppyData bundled config resolves residential, mobile, and datacenter pools."""
    config = load_provider_config(ProxyProviderName.FLOPPYDATA)
    assert config.supported_protocols == (
        ProxyServerProtocol.HTTP,
        ProxyServerProtocol.HTTPS,
        ProxyServerProtocol.SOCKS5,
    )
    assert set(config.pools) == {
        ProxyPoolType.RESIDENTIAL,
        ProxyPoolType.MOBILE,
        ProxyPoolType.DATACENTER,
    }

    res = resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)
    assert res.hosts == {"default": "geo.g-w.info"}
    assert res.ports == {"http": 10080, "https": 10443, "socks5": 10800}
    assert not res.rotation.rotation_flag
    assert "state" in res.supported_main_params
    assert "asn" in res.supported_main_params
    assert "udp" in res.supported_extra_params
    assert res.auth_format.extra_params["type"].default == "residential"

    dc = resolve_pool_config(config, ProxyPoolType.DATACENTER)
    assert dc.hosts == {"default": "geo.g-w.info"}
    assert dc.ports == {"http": 10080, "https": 10443, "socks5": 10800}
    assert "country" in dc.supported_main_params
    assert "city" in dc.supported_main_params
    assert "lifetime" in dc.supported_main_params
    assert "state" not in dc.supported_main_params
    assert "asn" not in dc.supported_main_params
    assert "udp" not in dc.supported_extra_params
    assert dc.auth_format.extra_params["type"].default == "datacenter"


def test_load_provider_config_decodo_all_pools_resolved() -> None:
    """Test Decodo bundled config resolves Residential, Mobile, ISP, and Datacenter pools cleanly."""
    config = load_provider_config(ProxyProviderName.DECODO)
    assert config.name == ProxyProviderName.DECODO
    assert set(config.supported_protocols) == {
        ProxyServerProtocol.HTTP,
        ProxyServerProtocol.HTTPS,
        ProxyServerProtocol.SOCKS5,
    }

    # 1. Residential pool
    assert ProxyPoolType.RESIDENTIAL in config.pools
    res = resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)
    assert res.hosts == {"default": "gate.decodo.com"}
    assert res.ports == {"default": 7000}
    assert res.auth_format.main_params["user"].key == "user"
    assert res.rotation.sticky is not None
    assert res.rotation.sticky.strategy == StickyStrategy.SESSION_ID
    assert res.rotation.sticky.param_name == "session"
    assert res.rotation.sticky.id_length == 8
    assert res.supported_main_params == frozenset(
        {
            "continent",
            "country",
            "state",
            "city",
            "zip_code",
            "asn",
            "os",
            "ip_version",
            "lifetime",
        }
    )
    assert res.supported_extra_params == frozenset({"geohash"})
    assert res.supported_params == frozenset(
        {
            "continent",
            "country",
            "state",
            "city",
            "zip_code",
            "asn",
            "os",
            "ip_version",
            "lifetime",
            "geohash",
        }
    )

    # 2. Mobile pool
    assert ProxyPoolType.MOBILE in config.pools
    mob = resolve_pool_config(config, ProxyPoolType.MOBILE)
    assert mob.hosts == {"default": "gate.decodo.com"}
    assert mob.ports == {"default": 7000}
    assert mob.auth_format.main_params["user"].key == "user"
    assert mob.rotation.sticky is not None
    assert mob.rotation.sticky.strategy == StickyStrategy.SESSION_ID
    assert mob.supported_main_params == frozenset(
        {"continent", "country", "state", "city", "zip_code", "asn", "lifetime"}
    )
    assert mob.supported_extra_params == frozenset({"geohash"})
    assert mob.supported_params == frozenset(
        {
            "country",
            "state",
            "city",
            "zip_code",
            "asn",
            "lifetime",
            "continent",
            "geohash",
        }
    )

    # 3. ISP & 4. Datacenter pools (datacenter extends isp)
    for pool_type, expected_host in (
        (ProxyPoolType.ISP, "isp.decodo.com"),
        (ProxyPoolType.DATACENTER, "dc.decodo.com"),
    ):
        assert pool_type in config.pools
        pool = resolve_pool_config(config, pool_type)
        assert pool.hosts == {"default": expected_host}
        assert pool.ports == {"default": 10000}
        assert pool.auth_format.main_params["user"].key == "user"
        assert pool.rotation.sticky is not None
        assert pool.rotation.sticky.strategy == StickyStrategy.PORT_RANGE
        assert pool.rotation.sticky.min_port == 10001
        assert pool.rotation.sticky.max_port == 63000
        assert pool.supported_main_params == frozenset(
            {"country", "state", "city", "asn"}
        )
        assert pool.supported_extra_params == frozenset({"ip"})
        assert pool.supported_params == frozenset(
            {"country", "state", "city", "asn", "ip"}
        )
        assert pool.auth_format.all_params["state"].allowed_countries == ("us",)


def test_load_provider_config_soax_all_pools_resolved() -> None:
    """Test SOAX bundled config resolves Residential and Mobile pools cleanly."""
    config = load_provider_config(ProxyProviderName.SOAX)
    assert config.name == ProxyProviderName.SOAX
    assert set(config.supported_protocols) == {
        ProxyServerProtocol.HTTP,
        ProxyServerProtocol.HTTPS,
        ProxyServerProtocol.SOCKS5,
    }

    # 1. Residential pool
    assert ProxyPoolType.RESIDENTIAL in config.pools
    res = resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)
    assert res.hosts == {"default": "proxy.soax.com"}
    assert res.ports == {"default": 1337}
    assert res.auth_format.target == AuthTarget.USERNAME
    assert "user" not in res.auth_format.param_order
    assert res.rotation.sticky is not None
    assert res.rotation.sticky.strategy == StickyStrategy.SESSION_ID
    assert res.rotation.sticky.param_name == "session"
    assert res.rotation.sticky.id_length == 8
    assert res.auth_format.all_params["country"].default is None
    assert res.auth_format.extra_params["network"].default == "res"
    assert res.supported_main_params == frozenset(
        {"country", "state", "city", "zip_code", "asn", "lifetime"}
    )
    assert res.supported_extra_params == frozenset(
        {"network", "isp", "prefer", "onerror", "rotate_requests"}
    )
    assert res.supported_params == frozenset(
        {
            "country",
            "state",
            "city",
            "zip_code",
            "asn",
            "lifetime",
            "network",
            "isp",
            "prefer",
            "onerror",
            "rotate_requests",
        }
    )

    # 2. Mobile pool
    assert ProxyPoolType.MOBILE in config.pools
    mob = resolve_pool_config(config, ProxyPoolType.MOBILE)
    assert mob.hosts == {"default": "proxy.soax.com"}
    assert mob.ports == {"default": 1337}
    assert mob.auth_format.target == AuthTarget.USERNAME
    assert "user" not in mob.auth_format.param_order
    assert mob.auth_format.extra_params["network"].default == "mob"
    assert mob.rotation.sticky is not None
    assert mob.rotation.sticky.strategy == StickyStrategy.SESSION_ID
    assert mob.rotation.sticky.param_name == "session"
    assert mob.rotation.sticky.id_length == 8
    assert mob.auth_format.all_params["country"].default is None
    assert mob.supported_main_params == frozenset(
        {"country", "state", "city", "zip_code", "asn", "lifetime"}
    )
    assert mob.supported_extra_params == frozenset(
        {"network", "isp", "prefer", "onerror", "rotate_requests"}
    )
    assert mob.supported_params == frozenset(
        {
            "country",
            "state",
            "city",
            "zip_code",
            "asn",
            "lifetime",
            "network",
            "isp",
            "prefer",
            "onerror",
            "rotate_requests",
        }
    )

    # 3. Unsupported pools
    assert ProxyPoolType.DATACENTER not in config.pools
    assert ProxyPoolType.ISP not in config.pools


def test_resolve_pool_config_supported_param_missing_from_order_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test resolving pool where supported_main_params contains items missing from param_order."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts:
    default: geo.iproyal.com
  ports: {default: 12321}
  auth_format:
    target: password
    param_order: [country]
pools:
  residential:
    supported_main_params: [country, city]
"""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)

    with pytest.raises(
        ConfigurationError,
        match="Supported parameter\\(s\\) missing from param_order",
    ):
        resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)


def test_resolve_pool_config_system_tokens_missing_from_order_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test resolve_pool_config validates session, rotation_flag, and iplock_flag in param_order."""
    yaml_content = """
name: custom_tokens
supported_protocols: [http]
common:
  hosts: {default: gate.example.com}
  ports: {default: 8000}
  auth_format:
    target: username
    param_order: [user]
    main_params:
      user: {style: value_only}
  rotation:
    rotation_flag: true
    sticky:
      strategy: session_id
      param_name: session
      ip_lock:
        iplock_flag: true
pools:
  residential:
    supported_main_params: []
"""
    config_file = tmp_path / "missing_system_tokens.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)

    with pytest.raises(
        ConfigurationError,
        match="iplock_flag, rotation_flag, session",
    ):
        resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)


def test_param_rule_config_deserialization_single_converter_normalized_to_tuple(
    tmp_path: Path,
) -> None:
    """Test 'converters: name' string is normalized to tuple ('name',) during structuring."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts:
    default: geo.iproyal.com
  ports: {default: 12321}
  auth_format:
    target: password
    param_order: [country]
    main_params:
      country:
        converters: lowercase
pools:
  residential:
    supported_main_params: [country]
"""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)
    assert config.common.auth_format is not None
    assert config.common.auth_format.all_params["country"].converters == ("lowercase",)


def test_param_rule_config_deserialization_converters_list_normalized_to_tuple(
    tmp_path: Path,
) -> None:
    """Test 'converters: [a, b]' is normalized to tuple ('a', 'b') during structuring."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts:
    default: geo.iproyal.com
  ports: {default: 12321}
  auth_format:
    target: password
    param_order: [country]
    main_params:
      country:
        converters:
          - get_attr_alpha_2
          - uppercase
pools:
  residential:
    supported_main_params: [country]
"""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)
    assert config.common.auth_format is not None
    assert config.common.auth_format.all_params["country"].converters == (
        "get_attr_alpha_2",
        "uppercase",
    )


def test_param_rule_config_deserialization_default(
    tmp_path: Path,
) -> None:
    """Test 'default' values are correctly parsed and applied by builder."""
    yaml_content = """
name: custom_soax
supported_protocols: [http]
common:
  hosts: {default: proxy.soax.com}
  ports: {default: 1337}
  auth_format:
    target: username
    separator: "_"
    param_order: [country, state]
    main_params:
      country:
        default: any
      state:
        default: all
pools:
  residential:
    supported_main_params: [country, state]
"""
    config_file = tmp_path / "soax_custom.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)
    assert config.common.auth_format is not None
    assert "user" not in config.common.auth_format.param_order
    assert config.common.auth_format.all_params["country"].default == "any"
    assert config.common.auth_format.all_params["state"].default == "all"

    from prostor import RotatingProxyProvider

    provider = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy()
    assert str(proxy) == "http://country-any_state-all:passw1@proxy.soax.com:1337"


def test_builder_key_only_flag_default(
    tmp_path: Path,
) -> None:
    """Test builder with key_only flag and default value."""
    yaml_content = """
name: custom_soax
supported_protocols: [http]
common:
  hosts: {default: proxy.soax.com}
  ports: {default: 1337}
  auth_format:
    target: username
    param_order: [flag]
    extra_params:
      flag:
        style: key_only
        key: prefix
        default: prefix
pools:
  residential:
    supported_extra_params: [flag]
"""
    config_file = tmp_path / "empty_tokens.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    from prostor import RotatingProxyProvider

    provider = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    proxy = provider.get_proxy()
    assert str(proxy) == "http://prefix:passw1@proxy.soax.com:1337"


def test_param_rule_config_deserialization_allowed_values(
    tmp_path: Path,
) -> None:
    """Test 'allowed_values' list in YAML is normalized to a lowercased tuple."""
    yaml_content = """
name: custom_os_provider
supported_protocols: [http]
common:
  hosts: {default: proxy.example.com}
  ports: {default: 8080}
  auth_format:
    target: username
    param_order: [os]
    main_params:
      os:
        allowed_values: [Windows, MacOS, Android]
pools:
  residential:
    supported_main_params: [os]
"""
    config_file = tmp_path / "os_custom.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)
    assert config.common.auth_format is not None
    assert config.common.auth_format.all_params["os"].allowed_values == (
        "windows",
        "macos",
        "android",
    )


def test_resolve_pool_config_deep_merges_auth_format_params(tmp_path: Path) -> None:
    """Test auth_format.main_params are merged as dictionaries across layers."""
    yaml_content = """
name: custom_decodo
supported_protocols: [http]
common:
  hosts: {default: gate.example.com}
  ports: {default: 7000}
  auth_format:
    target: username
    param_order: [country, city, state]
    main_params:
      country:
        converters: [lowercase]
      city:
        converters: [lowercase]
      state:
        converters: [lowercase, add_us_prefix]
pools:
  isp:
    auth_format:
      main_params:
        state:
          converters: [lowercase]
    supported_main_params: [country, city, state]
"""
    config_file = tmp_path / "deep_merge.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)
    resolved = resolve_pool_config(config, ProxyPoolType.ISP)

    assert "country" in resolved.auth_format.all_params
    assert "city" in resolved.auth_format.all_params
    assert "state" in resolved.auth_format.all_params
    assert resolved.auth_format.all_params["country"].converters == ("lowercase",)
    assert resolved.auth_format.all_params["city"].converters == ("lowercase",)
    assert resolved.auth_format.all_params["state"].converters == ("lowercase",)


def test_resolve_pool_config_extends_inherits_parent_pool(tmp_path: Path) -> None:
    """Test pool inherits host, ports, rotation, and params from extended pool."""
    yaml_content = """
name: custom_decodo
supported_protocols: [http]
common:
  hosts: {default: gate.example.com}
  ports: {default: 7000}
  auth_format:
    target: username
    param_order: [country]
    main_params:
      country:
        converters: [lowercase]
pools:
  isp:
    hosts: {default: isp.example.com}
    ports: {default: 10000}
    rotation:
      sticky:
        strategy: port_range
        min_port: 10001
        max_port: 63000
    supported_main_params: [country]
  datacenter:
    extends: isp
    hosts: {default: dc.example.com}
"""
    config_file = tmp_path / "extends.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)
    resolved = resolve_pool_config(config, ProxyPoolType.DATACENTER)

    assert resolved.hosts == {"default": "dc.example.com"}
    assert resolved.ports == {"default": 10000}
    assert resolved.rotation.sticky is not None
    assert resolved.rotation.sticky.strategy == StickyStrategy.PORT_RANGE
    assert resolved.rotation.sticky.min_port == 10001
    assert resolved.rotation.sticky.max_port == 63000
    assert resolved.supported_params == frozenset({"country"})


def test_resolve_pool_config_circular_extends_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test circular extends inheritance chain raises ConfigurationError."""
    yaml_content = """
name: custom_decodo
supported_protocols: [http]
common:
  hosts: {default: gate.example.com}
  ports: {default: 7000}
  auth_format:
    target: username
    param_order: [country]
pools:
  isp:
    extends: datacenter
    hosts: {default: isp.example.com}
    supported_main_params: [country]
  datacenter:
    extends: isp
    hosts: {default: dc.example.com}
    supported_main_params: [country]
"""
    config_file = tmp_path / "circular.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)

    with pytest.raises(ConfigurationError, match="Circular extends reference detected"):
        resolve_pool_config(config, ProxyPoolType.DATACENTER)


def test_resolve_pool_config_extends_unknown_pool_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test extends referencing an unconfigured pool raises ConfigurationError."""
    yaml_content = """
name: custom_decodo
supported_protocols: [http]
common:
  hosts: {default: gate.example.com}
  ports: {default: 7000}
  auth_format:
    target: username
    param_order: [country]
pools:
  datacenter:
    extends: mobile
    hosts: {default: dc.example.com}
    supported_main_params: [country]
"""
    config_file = tmp_path / "unknown_pool.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)

    with pytest.raises(
        ConfigurationError, match="Pool 'mobile' referenced in extends is not supported"
    ):
        resolve_pool_config(config, ProxyPoolType.DATACENTER)


def test_resolve_pool_config_missing_auth_format_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test resolving pool with no auth_format in common or pool raises ConfigurationError."""
    yaml_content = """
name: custom_decodo
supported_protocols: [http]
common:
  hosts: {default: gate.example.com}
  ports: {default: 7000}
pools:
  datacenter:
    hosts: {default: dc.example.com}
"""
    config_file = tmp_path / "no_auth_format.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)

    with pytest.raises(ConfigurationError, match="Auth format is not specified"):
        resolve_pool_config(config, ProxyPoolType.DATACENTER)


def test_resolve_pool_config_common_auth_format_none_pool_defines_it(
    tmp_path: Path,
) -> None:
    """Test resolving pool when common has no auth_format but pool defines it."""
    yaml_content = """
name: custom_decodo
supported_protocols: [http]
common:
  hosts: {default: gate.example.com}
  ports: {default: 7000}
pools:
  datacenter:
    hosts: {default: dc.example.com}
    auth_format:
      target: username
      param_order: [country]
    supported_main_params: [country]
"""
    config_file = tmp_path / "pool_auth_format.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)
    resolved = resolve_pool_config(config, ProxyPoolType.DATACENTER)

    assert resolved.auth_format.target == AuthTarget.USERNAME
    assert resolved.auth_format.param_order == ("country",)


def test_load_config_non_dict_root_raises_configuration_error(tmp_path: Path) -> None:
    """Test YAML with list root raises ConfigurationError."""
    yaml_content = """
- item1
- item2
"""
    config_file = tmp_path / "list_root.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(ConfigurationError, match="Invalid YAML structure"):
        load_custom_provider_config(config_file)


def test_load_config_os_error_raises_configuration_error(
    tmp_path: Path, mocker: MockerFixture
) -> None:
    """Test OSError when reading config file raises ConfigurationError."""
    config_file = tmp_path / "os_error.yaml"
    config_file.write_text("dummy", encoding="utf-8")

    mocker.patch.object(Path, "read_text", side_effect=OSError("Disk failure"))

    with pytest.raises(
        ConfigurationError, match=r"Failed to read specification file:.*Disk failure"
    ):
        load_custom_provider_config(config_file)


def test_resolve_pool_config_missing_host_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test resolving pool with no host in common or pool raises ConfigurationError."""
    yaml_content = """
name: custom_decodo
supported_protocols: [http]
common:
  ports: {default: 7000}
  auth_format:
    target: username
    param_order: [country]
pools:
  datacenter:
    supported_main_params: [country]
"""
    config_file = tmp_path / "no_host.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)

    with pytest.raises(ConfigurationError, match="Host is not specified"):
        resolve_pool_config(config, ProxyPoolType.DATACENTER)


def test_load_config_lifetime_range_parsed_correctly(tmp_path: Path) -> None:
    """Test min_lifetime and max_lifetime in ParamRuleConfig are parsed into timedelta."""
    yaml_content = """
name: custom_decodo
supported_protocols: [http]
common:
  hosts: {default: test.host.com}
  ports: {default: 7000}
  auth_format:
    target: username
    param_order: [lifetime]
    main_params:
      lifetime:
        style: kv
        key: ttl
        min_lifetime: 10s
        max_lifetime: 24h
pools:
  residential:
    supported_main_params: [lifetime]
"""
    config_file = tmp_path / "lifetime_range.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)
    rule = config.common.auth_format.all_params["lifetime"]

    assert rule.min_lifetime == timedelta(seconds=10)
    assert rule.max_lifetime == timedelta(hours=24)


def test_provider_config_is_strictly_immutable() -> None:
    """Test that ProviderConfig has no _resolved_pools and raises FrozenInstanceError on modification."""
    config = load_provider_config(ProxyProviderName.IPROYAL)
    assert not hasattr(config, "_resolved_pools")

    with pytest.raises(attrs.exceptions.FrozenInstanceError):
        config.name = ProxyProviderName.DECODO  # type: ignore[misc]


def test_concurrent_load_and_resolve_config() -> None:
    """Test multi-threaded concurrent calls to load_provider_config and resolve_pool_config."""

    def worker() -> tuple[object, object]:
        cfg = load_provider_config(ProxyProviderName.IPROYAL)
        pool = resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)
        return cfg, pool

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(worker) for _ in range(50)]
        results = [f.result() for f in futures]

    first_cfg, first_pool = results[0]
    for cfg, pool in results:
        assert cfg is first_cfg
        assert pool is first_pool


def test_concurrent_clear_config_cache_safety() -> None:
    """Test that clear_config_cache can be called concurrently with cache reads without error."""

    def reader() -> None:
        for _ in range(20):
            cfg = load_provider_config(ProxyProviderName.IPROYAL)
            resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)

    def clearer() -> None:
        for _ in range(10):
            clear_config_cache()

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        read_futures = [executor.submit(reader) for _ in range(4)]
        clear_futures = [executor.submit(clearer) for _ in range(4)]
        for f in read_futures + clear_futures:
            f.result()


def test_iplock_config_valid_session_key() -> None:
    """Test IpLockConfig initializes successfully with session_key."""
    cfg = IpLockConfig(session_key="session_iplock")
    assert cfg.session_key == "session_iplock"
    assert cfg.iplock_flag is False


def test_iplock_config_valid_flag() -> None:
    """Test IpLockConfig initializes successfully with flag."""
    cfg = IpLockConfig(iplock_flag=True)
    assert cfg.iplock_flag is True
    assert cfg.session_key is None


def test_iplock_config_empty_raises_configuration_error() -> None:
    """Test IpLockConfig without session_key and flag raises ConfigurationError."""
    with pytest.raises(
        ConfigurationError,
        match="IpLockConfig must specify either 'session_key' or 'iplock_flag: true'",
    ):
        IpLockConfig()


def test_iplock_config_both_specified_raises_configuration_error() -> None:
    """Test IpLockConfig with both session_key and flag raises ConfigurationError."""
    with pytest.raises(
        ConfigurationError,
        match="IpLockConfig cannot specify both 'session_key' and 'iplock_flag: true'",
    ):
        IpLockConfig(session_key="key", iplock_flag=True)


@pytest.mark.parametrize(
    (
        "provider_name",
        "pool_type",
        "expected_session_key",
        "expected_iplock_flag",
        "expected_lifetime_incompatible_with_iplock",
    ),
    [
        (ProxyProviderName.SOAX, ProxyPoolType.RESIDENTIAL, None, True, True),
        (
            ProxyProviderName.NODEMAVEN,
            ProxyPoolType.RESIDENTIAL,
            None,
            True,
            True,
        ),
        (
            ProxyProviderName.DECODO,
            ProxyPoolType.RESIDENTIAL,
            "session_iplock",
            False,
            False,
        ),
        (
            ProxyProviderName.OXYLABS,
            ProxyPoolType.RESIDENTIAL,
            "sessid_oneip",
            False,
            False,
        ),
        (
            ProxyProviderName.EVOMI,
            ProxyPoolType.RESIDENTIAL,
            "lockedsession",
            False,
            True,
        ),
        (
            ProxyProviderName.IPROYAL,
            ProxyPoolType.RESIDENTIAL,
            None,
            True,
            False,
        ),
        (
            ProxyProviderName.FLOPPYDATA,
            ProxyPoolType.RESIDENTIAL,
            None,
            True,
            True,
        ),
    ],
)
def test_load_provider_config_ip_lock_configured_providers(
    provider_name: ProxyProviderName,
    pool_type: ProxyPoolType,
    expected_session_key: str | None,
    expected_iplock_flag: bool,
    expected_lifetime_incompatible_with_iplock: bool,
) -> None:
    """Test provider configurations correctly load and resolve ip_lock settings."""
    cfg = load_provider_config(provider_name)
    pool = resolve_pool_config(cfg, pool_type)
    assert pool.rotation.sticky is not None
    ip_lock = pool.rotation.sticky.ip_lock
    assert ip_lock is not None
    assert ip_lock.session_key == expected_session_key
    assert ip_lock.iplock_flag is expected_iplock_flag
    lifetime_rule = pool.auth_format.main_params.get("lifetime")
    has_iplock_conflict = lifetime_rule is not None and "ip_lock" in (
        lifetime_rule.incompatible_with or ()
    )
    assert has_iplock_conflict is expected_lifetime_incompatible_with_iplock


def test_load_provider_config_ip_lock_unsupported_pool() -> None:
    """Test pools with port_range or without ip_lock have ip_lock=None."""
    cfg = load_provider_config(ProxyProviderName.DECODO)
    pool = resolve_pool_config(cfg, ProxyPoolType.ISP)
    assert pool.rotation.sticky is not None
    assert pool.rotation.sticky.ip_lock is None


def test_load_provider_config_iproyal_pools_resolved() -> None:
    """Test IPRoyal bundled config resolves Residential pool and rejects Mobile, Datacenter, and ISP."""
    config = load_provider_config(ProxyProviderName.IPROYAL)
    assert ProxyPoolType.RESIDENTIAL in config.pools
    assert ProxyPoolType.MOBILE not in config.pools
    assert ProxyPoolType.DATACENTER not in config.pools
    assert ProxyPoolType.ISP not in config.pools

    res = resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)
    assert res.supported_main_params == frozenset(
        {"continent", "country", "state", "city", "lifetime"}
    )
    assert res.supported_extra_params == frozenset(
        {
            "region",
            "isp",
            "geolocation",
            "streaming",
            "skipispstatic",
            "skipipslist",
            "forcerandom",
        }
    )
    assert res.supported_params == frozenset(
        {
            "continent",
            "country",
            "state",
            "city",
            "lifetime",
            "region",
            "isp",
            "geolocation",
            "streaming",
            "skipispstatic",
            "skipipslist",
            "forcerandom",
        }
    )


def test_pool_config_supported_params_combines_main_and_extra() -> None:
    """Test PoolConfig.supported_params returns main and extra parameters concatenated."""
    pool = PoolConfig(
        supported_main_params=("country", "state"),
        supported_extra_params=("dns", "ip"),
    )
    assert pool.supported_params == ("country", "state", "dns", "ip")


def test_load_provider_config_main_and_extra_param_collision_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test loading YAML with colliding parameter names in main_params and extra_params raises ConfigurationError."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts:
    default: geo.iproyal.com
  ports: {default: 12321}
  auth_format:
    target: password
    param_order: [passw, country]
    main_params:
      country:
        style: kv
    extra_params:
      country:
        style: kv
pools:
  residential:
    supported_main_params: [country]
"""
    config_file = tmp_path / "collision.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(
        ConfigurationError,
        match="Failed to parse or validate provider config for custom config",
    ) as exc_info:
        load_custom_provider_config(config_file)

    assert (
        "Parameter name collision between main_params and extra_params: country"
        in repr(exc_info.value.__cause__)
    )


def test_resolve_pool_config_child_introduces_new_extra_param_rule(
    tmp_path: Path,
) -> None:
    """Test child pool introducing a new parameter rule not defined in common merges cleanly."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts:
    default: geo.iproyal.com
  ports: {default: 12321}
  auth_format:
    target: password
    param_order: [passw, country, streaming]
    main_params:
      passw:
        style: value_only
      country:
        style: kv
    extra_params: {}
pools:
  residential:
    auth_format:
      extra_params:
        streaming:
          style: kv
          key: streaming
    supported_main_params: [country]
    supported_extra_params: [streaming]
"""
    config_file = tmp_path / "new_extra.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    cfg = load_custom_provider_config(config_file)
    res = resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)
    assert "streaming" in res.auth_format.extra_params
    assert res.auth_format.extra_params["streaming"].key == "streaming"


def test_param_relations_parsing_inheritance_and_reset(tmp_path: Path) -> None:
    """Test parsing, inheritance, single-string normalization, None handling, and [] reset."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts:
    default: geo.iproyal.com
  ports: {default: 12321}
  auth_format:
    target: password
    param_order: [passw, country, a, b, c]
    main_params:
      passw:
        style: value_only
      country:
        style: kv
    extra_params:
      a:
        style: kv
        requires: sticky
        incompatible_with: null
      b:
        style: kv
        requires: [a, country]
        incompatible_with: [ip_lock]
      c:
        style: kv
        requires: [b]
pools:
  residential:
    supported_main_params: [country]
    supported_extra_params: [a, b, c]
  mobile:
    extends: residential
    auth_format:
      extra_params:
        a:
          requires: []
        b:
          incompatible_with: []
"""
    config_file = tmp_path / "relations_inherit.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    cfg = load_custom_provider_config(config_file)

    res = resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)
    assert res.auth_format.extra_params["a"].requires == ("sticky",)
    assert res.auth_format.extra_params["a"].incompatible_with == ()
    assert res.auth_format.extra_params["b"].requires == ("a", "country")
    assert res.auth_format.extra_params["b"].incompatible_with == ("ip_lock",)

    mob = resolve_pool_config(cfg, ProxyPoolType.MOBILE)
    assert mob.auth_format.extra_params["a"].requires == ()
    assert mob.auth_format.extra_params["b"].requires == ("a", "country")
    assert mob.auth_format.extra_params["b"].incompatible_with == ()


def test_param_relations_diamond_dag_succeeds(tmp_path: Path) -> None:
    """Test non-cyclic diamond requires dependency graph passes cycle detection."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts:
    default: geo.iproyal.com
  ports: {default: 12321}
  auth_format:
    target: password
    param_order: [passw, base, left, right, top]
    main_params:
      passw: {style: value_only}
    extra_params:
      base: {style: kv}
      left: {style: kv, requires: [base]}
      right: {style: kv, requires: [base]}
      top: {style: kv, requires: [left, right]}
pools:
  residential:
    supported_extra_params: [base, left, right, top]
"""
    config_file = tmp_path / "diamond.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    cfg = load_custom_provider_config(config_file)
    res = resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)
    assert res.auth_format.extra_params["top"].requires == ("left", "right")


@pytest.mark.parametrize(
    ("extra_params_yaml", "expected_match"),
    [
        (
            "      a: {style: kv, requires: [nonexistent]}",
            "references unknown requires target 'nonexistent'",
        ),
        (
            "      a: {style: kv, incompatible_with: ['']}",
            "references unknown incompatible_with target ''",
        ),
        (
            "      a: {style: kv, requires: [a]}",
            "cannot reference itself in 'requires'",
        ),
        (
            "      a: {style: kv, incompatible_with: [a]}",
            "cannot reference itself in 'incompatible_with'",
        ),
        (
            "      a: {style: kv, requires: [sticky], incompatible_with: [sticky]}",
            "has contradictory requires and incompatible_with for: sticky",
        ),
        (
            "      a: {style: kv, requires: [b]}\n      b: {style: kv, incompatible_with: [a]}",
            "Contradictory rules.*'a' requires 'b', which lists 'a' in incompatible_with",
        ),
        (
            "      a: {style: kv, requires: [b]}\n      b: {style: kv, requires: [a]}",
            "Circular 'requires' dependency detected",
        ),
    ],
)
def test_param_relations_invalid_config_raises_configuration_error(
    tmp_path: Path, extra_params_yaml: str, expected_match: str
) -> None:
    """Test invalid requires/incompatible_with configurations raise ConfigurationError."""
    yaml_content = f"""
name: custom_iproyal
supported_protocols: [http]
common:
  hosts:
    default: geo.iproyal.com
  ports: {{default: 12321}}
  auth_format:
    target: password
    param_order: [passw, a, b]
    main_params:
      passw: {{style: value_only}}
    extra_params:
{extra_params_yaml}
pools:
  residential:
    supported_extra_params: [a]
"""
    config_file = tmp_path / "invalid_relations.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    cfg = load_custom_provider_config(config_file)
    with pytest.raises(ConfigurationError, match=expected_match):
        resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)


def test_merge_param_rule_preserves_kv_separator_and_style_overrides(
    tmp_path: Path,
) -> None:
    """Test _merge_param_rule preserves kv_separator, inherits default_style, and allows overriding style to kv."""
    yaml_content = """
name: custom_soax
supported_protocols: [http]
common:
  hosts: {default: proxy.soax.com}
  ports: {default: 1337}
  auth_format:
    target: username
    default_style: value_only
    param_order: [country, state, session, lifetime]
    main_params:
      country:
        converters: [get_attr_alpha_2, lowercase]
      state:
        style: value_only
        key: region
        converters: [get_subdivision_short_code, lowercase]
      session:
        style: kv
        converters: [raw]
      lifetime:
        style: kv
        key: rotate-timed
        kv_separator: "_"
        converters: [timedelta_to_seconds]
        min_lifetime: 10s
        max_lifetime: 7d
  rotation:
    sticky:
      strategy: session_id
      param_name: session
      id_length: 8
pools:
  residential:
    auth_format:
      main_params:
        state:
          style: kv
        lifetime:
          max_lifetime: 1h
    supported_main_params: [country, state, lifetime]
"""
    config_file = tmp_path / "merge_kv_sep_style.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")

    from prostor import RotatingProxyProvider

    provider = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    proxy = provider.get_proxy(sticky=True, country="US", state="NY", lifetime="30m")
    assert proxy.username is not None
    assert proxy.username.startswith("us-region-ny-session-")
    assert proxy.username.endswith("-rotate-timed_1800")


def test_resolve_pool_config_pool_cache_guards_against_id_reuse(
    tmp_path: Path, mocker: MockerFixture
) -> None:
    """Test _POOL_CACHE verifies object identity so id() reuse never returns stale pool config."""
    yaml_a = tmp_path / "a.yaml"
    yaml_a.write_text(
        """
name: custom_a
supported_protocols: [http]
common:
  hosts: {default: host-a.example.com}
  ports: {default: 1000}
  auth_format:
    target: password
    param_order: [passw]
    main_params:
      passw: {style: value_only}
pools:
  residential:
    supported_main_params: []
""",
        encoding="utf-8",
    )
    yaml_b = tmp_path / "b.yaml"
    yaml_b.write_text(
        """
name: custom_b
supported_protocols: [http]
common:
  hosts: {default: host-b.example.com}
  ports: {default: 2000}
  auth_format:
    target: password
    param_order: [passw]
    main_params:
      passw: {style: value_only}
pools:
  residential:
    supported_main_params: []
""",
        encoding="utf-8",
    )
    cfg_a = load_custom_provider_config(yaml_a)
    cfg_b = load_custom_provider_config(yaml_b)

    mocker.patch("prostor.config.id", return_value=999_999_999)
    res_a = resolve_pool_config(cfg_a, ProxyPoolType.RESIDENTIAL)
    res_b = resolve_pool_config(cfg_b, ProxyPoolType.RESIDENTIAL)

    assert res_a.hosts == {"default": "host-a.example.com"}
    assert res_b.hosts == {"default": "host-b.example.com"}
    assert res_a is not res_b


@pytest.mark.parametrize("builtin_name", ["iproyal", "IPRoyal", "  soax  "])
def test_load_custom_provider_config_rejects_builtin_provider_name(
    tmp_path: Path, builtin_name: str
) -> None:
    """Test load_custom_provider_config raises ConfigurationError for built-in provider names."""
    yaml_content = f"""
name: "{builtin_name}"
supported_protocols: [http]
common:
  hosts: {{default: custom.example.com}}
  ports: {{default: 8080}}
  auth_format:
    target: username
    param_order: [user]
pools:
  residential:
    supported_main_params: []
"""
    config_file = tmp_path / "builtin_collision.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(
        ConfigurationError,
        match="Custom configuration cannot use built-in provider name",
    ):
        load_custom_provider_config(config_file)


@pytest.mark.parametrize("bad_name", ["", "   ", 123, None])
def test_load_custom_provider_config_rejects_invalid_or_empty_name(
    tmp_path: Path, bad_name: object
) -> None:
    """Test load_custom_provider_config raises ConfigurationError when YAML name is empty or non-string."""
    name_repr = "null" if bad_name is None else repr(bad_name)
    yaml_content = f"""
name: {name_repr}
supported_protocols: [http]
common:
  hosts: {{default: custom.example.com}}
  ports: {{default: 8080}}
  auth_format:
    target: username
    param_order: [user]
pools:
  residential:
    supported_main_params: []
"""
    config_file = tmp_path / "invalid_name.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(
        ConfigurationError,
        match="Failed to parse or validate provider config for custom config",
    ) as exc_info:
        load_custom_provider_config(config_file)

    assert "Provider 'name' must be a non-empty string" in repr(
        exc_info.value.__cause__
    )


def test_load_custom_provider_config_cache_reuses_instance(tmp_path: Path) -> None:
    """Test consecutive load_custom_provider_config calls return the cached ProviderConfig."""
    yaml_content = """
name: My_Custom_Gateway
supported_protocols: [http]
common:
  hosts: {default: custom.example.com}
  ports: {default: 8080}
  auth_format:
    target: username
    param_order: [user]
pools:
  residential:
    supported_main_params: []
"""
    config_file = tmp_path / "cached_custom.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")

    cfg1 = load_custom_provider_config(config_file)
    cfg2 = load_custom_provider_config(config_file)
    assert cfg1 is cfg2
    assert cfg1.name == "my_custom_gateway"


def test_resolve_pool_config_inherits_and_overrides_rotation_flag_and_empty_lists(
    tmp_path: Path,
) -> None:
    """Test rotation_flag inheritance and clearing list fields with [] or null in child pools."""
    yaml_content = """
name: custom_inherit_lists
supported_protocols: [http]
common:
  hosts: {default: gate.example.com}
  ports: {default: 8080}
  auth_format:
    target: username
    param_order: [user, country, state, mode, session, rotation_flag]
    main_params:
      user: {style: value_only}
      country:
        style: kv
        converters: [get_attr_alpha_2, lowercase]
      state:
        style: kv
        allowed_countries: [us]
        converters: [get_subdivision_short_code, lowercase]
      rotation_flag: {style: key_only, key: rotate}
    extra_params:
      mode:
        style: kv
        allowed_values: [fast, safe]
        converters: null
  rotation:
    rotation_flag: true
    sticky:
      strategy: numeric_session_id
      param_name: session
pools:
  residential:
    rotation:
      sticky:
        strategy: numeric_session_id
        param_name: session
        min_session_id: 1
        max_session_id: 100
    supported_main_params: [country, state]
    supported_extra_params: [mode]
  datacenter:
    extends: residential
    rotation:
      rotation_flag: false
    auth_format:
      main_params:
        state:
          allowed_countries: []
          converters: []
      extra_params:
        mode:
          allowed_values: []
    supported_extra_params: []
"""
    config_file = tmp_path / "inherit_lists.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    cfg = load_custom_provider_config(config_file)

    res = resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)
    assert res.rotation.rotation_flag is True
    assert res.auth_format.main_params["state"].allowed_countries == ("us",)
    assert res.auth_format.extra_params["mode"].converters == ()
    assert res.supported_extra_params == frozenset({"mode"})

    dc = resolve_pool_config(cfg, ProxyPoolType.DATACENTER)
    assert dc.rotation.rotation_flag is False
    assert dc.auth_format.main_params["state"].allowed_countries == ()
    assert dc.auth_format.main_params["state"].converters == ()
    assert dc.auth_format.extra_params["mode"].allowed_values == ()
    assert dc.supported_extra_params == frozenset()


def test_resolve_pool_config_cross_level_main_and_extra_collision_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test collision between inherited main_params and pool extra_params raises ConfigurationError."""
    yaml_content = """
name: custom_cross_collision
supported_protocols: [http]
common:
  hosts: {default: proxy.example.com}
  ports: {default: 8080}
  auth_format:
    target: username
    param_order: [user, mode]
    main_params:
      user: {style: value_only}
      mode: {style: kv}
pools:
  residential:
    auth_format:
      extra_params:
        mode: {style: kv}
    supported_main_params: [mode]
"""
    config_file = tmp_path / "cross_collision.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    cfg = load_custom_provider_config(config_file)

    with pytest.raises(
        ConfigurationError,
        match="Parameter name collision between main_params and extra_params for provider 'custom_cross_collision', pool 'residential': mode",
    ):
        resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)


def test_param_rule_config_scalar_allowed_countries_and_allowed_values_normalized(
    tmp_path: Path,
) -> None:
    """Test scalar string values in allowed_countries and allowed_values normalize to 1-tuples."""
    yaml_content = """
name: custom_scalar_constraints
supported_protocols: [http]
common:
  hosts: {default: proxy.example.com}
  ports: {default: 8080}
  auth_format:
    target: username
    param_order: [user, state, anon]
    main_params:
      user: {style: value_only}
      state:
        style: kv
        allowed_countries: US
    extra_params:
      anon:
        style: kv
        allowed_values: 1
pools:
  residential:
    supported_main_params: [state]
    supported_extra_params: [anon]
"""
    config_file = tmp_path / "scalar_constraints.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    cfg = load_custom_provider_config(config_file)

    assert cfg.common.auth_format is not None
    assert cfg.common.auth_format.main_params["state"].allowed_countries == ("us",)
    assert cfg.common.auth_format.extra_params["anon"].allowed_values == ("1",)


def test_resolve_pool_config_sticky_partial_override_and_strategy_switch(
    tmp_path: Path,
) -> None:
    """Test StickyConfig partial merge preserves base fields and strategy switch resets them."""
    from prostor.config import _CONVERTER, _merge_rotation
    from prostor.models import RotationConfig, StickyConfig

    yaml_content = """
name: custom_sticky_merge
supported_protocols: [http]
common:
  hosts: {default: proxy.example.com}
  ports: {default: 8080}
  auth_format:
    target: username
    param_order: [user, session]
    main_params:
      user: {style: value_only}
      session: {style: kv}
  rotation:
    sticky:
      strategy: numeric_session_id
      param_name: session
      ip_lock:
        session_key: locked_session
pools:
  residential:
    rotation:
      sticky:
        min_session_id: 10
        max_session_id: 20
    supported_main_params: []
  datacenter:
    rotation:
      sticky:
        strategy: port_range
        min_port: 10001
        max_port: 10010
    supported_main_params: []
"""
    config_file = tmp_path / "sticky_merge.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    cfg = load_custom_provider_config(config_file)

    res = resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)
    assert res.rotation.sticky is not None
    assert res.rotation.sticky.strategy == StickyStrategy.NUMERIC_SESSION_ID
    assert res.rotation.sticky.param_name == "session"
    assert res.rotation.sticky.min_session_id == 10
    assert res.rotation.sticky.max_session_id == 20
    assert res.rotation.sticky.ip_lock == IpLockConfig(session_key="locked_session")

    dc = resolve_pool_config(cfg, ProxyPoolType.DATACENTER)
    assert dc.rotation.sticky is not None
    assert dc.rotation.sticky.strategy == StickyStrategy.PORT_RANGE
    assert dc.rotation.sticky.ip_lock is None

    # Direct Python construction fallback (without explicit_fields) and non-dict hook fallback
    base_rot = RotationConfig(
        sticky=StickyConfig(strategy=StickyStrategy.PORT_RANGE, min_port=8001)
    )
    same_strat = RotationConfig(
        sticky=StickyConfig(strategy=StickyStrategy.PORT_RANGE, max_port=9000)
    )
    diff_strat = RotationConfig(sticky=StickyConfig(strategy=StickyStrategy.SESSION_ID))
    merged_same = _merge_rotation(base_rot, same_strat)
    assert merged_same is not None and merged_same.sticky is not None
    assert merged_same.sticky.min_port == 8001
    assert merged_same.sticky.max_port == 9000
    merged_diff = _merge_rotation(base_rot, diff_strat)
    assert merged_diff is not None and merged_diff.sticky is not None
    assert merged_diff.sticky.min_port is None

    merged_from_none = _merge_rotation(RotationConfig(), diff_strat)
    assert merged_from_none is not None and merged_from_none.sticky == diff_strat.sticky

    with pytest.raises(TypeError):
        _CONVERTER.structure("not_a_dict", StickyConfig)


@pytest.mark.parametrize(
    ("yaml_patch", "expected_msg"),
    [
        (
            "param_order: [user, country, country, lifetime, session]",
            "Duplicate token\\(s\\) in param_order",
        ),
        (
            "min_lifetime: 2h\n        max_lifetime: 1h",
            "min_lifetime cannot exceed max_lifetime",
        ),
        ("id_length: 0", "Sticky 'id_length' must be >= 1"),
        (
            "strategy: port_range\n      min_port: 0\n      max_port: 100",
            "Invalid min_port=0",
        ),
        (
            "strategy: port_range\n      min_port: 100\n      max_port: 70000",
            "Invalid max_port=70000",
        ),
        (
            "strategy: numeric_session_id\n      min_session_id: 0\n      max_session_id: 10",
            "Invalid min_session_id=0",
        ),
        (
            "strategy: numeric_session_id\n      min_session_id: 20\n      max_session_id: 10",
            "Invalid numeric session ID range",
        ),
    ],
)
def test_resolve_pool_config_validates_schema_invariants(
    tmp_path: Path, yaml_patch: str, expected_msg: str
) -> None:
    """Test resolve_pool_config enforces param_order uniqueness and bounds invariants."""
    base_yaml = """
name: custom_invariants
supported_protocols: [http]
common:
  hosts: {default: proxy.example.com}
  ports: {default: 8080}
  auth_format:
    target: username
    param_order: [user, country, lifetime, session]
    main_params:
      user: {style: value_only}
      country: {style: kv}
      lifetime:
        style: kv
        converters: [timedelta_to_minutes]
        min_lifetime: 1m
        max_lifetime: 2h
      session: {style: kv}
  rotation:
    sticky:
      strategy: session_id
      id_length: 8
pools:
  residential:
    supported_main_params: [country, lifetime]
"""
    patched = base_yaml
    if "param_order:" in yaml_patch:
        patched = patched.replace(
            "param_order: [user, country, lifetime, session]", yaml_patch
        )
    elif "min_lifetime:" in yaml_patch:
        patched = patched.replace(
            "min_lifetime: 1m\n        max_lifetime: 2h", yaml_patch
        )
    elif "id_length:" in yaml_patch:
        patched = patched.replace("id_length: 8", yaml_patch)
    else:
        patched = patched.replace(
            "strategy: session_id\n      id_length: 8", yaml_patch
        )

    config_file = tmp_path / "invariants.yaml"
    config_file.write_text(patched, encoding="utf-8")
    cfg = load_custom_provider_config(config_file)

    with pytest.raises(ConfigurationError, match=expected_msg):
        resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)


def test_pool_cache_prunes_dead_entries_on_gc(tmp_path: Path) -> None:
    """Test _POOL_CACHE automatically removes entries when ProviderConfig is garbage collected."""
    import gc

    from prostor.config import _POOL_CACHE

    config_file = tmp_path / "gc_cache.yaml"
    config_file.write_text(SAMPLE_YAML_CONTENT, encoding="utf-8")

    cfg = load_custom_provider_config(config_file)
    resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)
    assert len(_POOL_CACHE) == 1

    # Reload removes cfg from _CONFIG_CACHE; dropping cfg lets GC collect it and trigger cleanup
    load_custom_provider_config(config_file, reload=True)
    del cfg
    gc.collect()

    assert len(_POOL_CACHE) == 0
