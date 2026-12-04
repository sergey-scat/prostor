"""Tests verifying exception and warning behavior per requirement rules."""

from pathlib import Path

import attrs
import pytest
from prostor import (
    ConfigurationError,
    ProxyPoolType,
    ProxyProviderName,
    ProxyServerProtocol,
    RotatingProxyProvider,
    UnsupportedParameterError,
    UnsupportedParameterWarning,
    UnsupportedPoolError,
    ValidationError,
)
from prostor.builder import _validate_param_relations, build_proxy
from prostor.config import (
    load_custom_provider_config,
    load_provider_config,
    resolve_pool_config,
)
from prostor.models import BuildRequest, RotationConfig, StickyConfig


def test_init_provider_unsupported_pool_raises_unsupported_pool_error() -> None:
    """Test initializing provider with unsupported pool raises UnsupportedPoolError immediately."""
    with pytest.raises(
        UnsupportedPoolError,
        match="Pool 'mobile' is not supported by provider 'webshare'",
    ):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.WEBSHARE,
            proxy_pool=ProxyPoolType.MOBILE,
            username="user1",
            password="pass1",
        )


def test_get_proxy_unsupported_protocol_raises_unsupported_parameter_error() -> None:
    """Test requesting HTTPS on Webshare (which supports only HTTP and SOCKS5) raises error."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="pass1",
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Protocol 'https' is not supported by provider 'webshare'",
    ):
        provider.get_proxy(protocol=ProxyServerProtocol.HTTPS)


def test_get_proxy_unsupported_lifetime_on_provider_raises_unsupported_parameter_error() -> (
    None
):
    """Test requesting sticky session on Webshare (which has no custom lifetime) raises error."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="pass1",
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'lifetime' is not supported by provider 'webshare'",
    ):
        provider.get_proxy(sticky=True, lifetime=120)


def test_get_proxy_unsupported_optional_param_strict_raises_error() -> None:
    """Test passing unsupported optional param raises UnsupportedParameterError by default."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'asn' is not supported by provider 'iproyal'",
    ):
        provider.get_proxy(asn=12345, country="US")


def test_get_proxy_unsupported_optional_param_lenient_emits_warning_and_ignores_in_url() -> (
    None
):
    """Test passing unsupported optional param with strict=False emits warning and is omitted."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameter 'asn' is not supported by provider 'iproyal'",
    ):
        proxy = provider.get_proxy(asn=12345, country="US")

    url = str(proxy)
    assert "asn" not in url
    assert "12345" not in url
    assert "country-us" in url


def test_get_proxy_webshare_datacenter_city_emits_warning_when_lenient() -> None:
    """Test passing city to Webshare datacenter pool with strict=False emits warning."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="user1",
        password="passw1",
    )

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'city' is not supported by provider 'webshare' for pool 'datacenter'",
    ):
        provider.get_proxy(city="New York", country="US")

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameter 'city' is not supported by provider 'webshare' for pool 'datacenter'",
    ):
        proxy = provider.get_proxy(city="New York", country="US", strict=False)

    url = str(proxy)
    assert "city" not in url
    assert "new_york" not in url
    assert "user1-us-rotate" in url


def test_from_config_active_param_missing_from_order_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test from_config raises ConfigurationError if sticky session param is missing from param_order."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts: {default: geo.iproyal.com}
  ports: {default: 12321}
  auth_format:
    target: password
    param_order: [country]
  rotation:
    sticky:
      strategy: session_id
      param_name: session
      id_length: 8
pools:
  residential:
    supported_main_params: [country]
"""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    with pytest.raises(
        ConfigurationError,
        match="Supported parameter\\(s\\) missing from param_order",
    ):
        RotatingProxyProvider.from_config(
            config_file,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
        )


def test_get_proxy_unsupported_country_on_pool_raises_unsupported_parameter_error(
    tmp_path: Path,
) -> None:
    """Test get_proxy raises UnsupportedParameterError when country is requested on a pool without country support."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts: {default: geo.iproyal.com}
  ports: {default: 12321}
  auth_format:
    target: password
    param_order: [city]
pools:
  residential:
    supported_main_params: [city]
"""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    provider = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'country' is not supported by provider 'custom_iproyal' for pool 'residential'",
    ):
        provider.get_proxy(country="US")


def test_builder_check_param_constraints_country_none_or_non_country_object(
    tmp_path: Path,
) -> None:
    """Test builder parameter constraints handling when country is None or lacks alpha_2 attribute."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts: {default: geo.iproyal.com}
  ports: {default: 12321}
  auth_format:
    target: username
    param_order: [user, country, state]
    main_params:
      user:
        style: value_only
      state:
        allowed_countries: [us]
pools:
  residential:
    supported_main_params: [country, state]
"""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)
    resolved_pool = resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)

    # 1. request.country is None with allowed_countries (raises in strict mode)
    req_none = BuildRequest(
        pool_type=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        protocol=ProxyServerProtocol.HTTP,
        is_sticky=False,
        state="CA",  # type: ignore[arg-type]
        country=None,
        is_strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'state' is only supported for countries: us",
    ):
        build_proxy(config, resolved_pool, req_none)

    # 2. request.country is an object without alpha_2 attribute (str fallback in lenient mode)
    class DummyCountry:
        name = "United States"

        def __str__(self) -> str:
            return "US"

    req_dummy = BuildRequest(
        pool_type=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        protocol=ProxyServerProtocol.HTTP,
        is_sticky=False,
        state="CA",  # type: ignore[arg-type]
        country=DummyCountry(),  # type: ignore[arg-type]
        is_strict=False,
    )
    proxy = build_proxy(config, resolved_pool, req_dummy)
    assert proxy.username == "u-country-US-state-CA"


def test_builder_resolve_session_unknown_sticky_strategy_returns_none(
    tmp_path: Path,
) -> None:
    """Test builder _resolve_session returns None when an unhandled sticky strategy is encountered."""
    yaml_content = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts: {default: geo.iproyal.com}
  ports: {default: 12321}
  auth_format:
    target: username
    param_order: [session]
  rotation:
    sticky:
      strategy: session_id
      param_name: session
      id_length: 8
pools:
  residential:
    supported_main_params: []
"""
    config_file = tmp_path / "custom_iproyal.yaml"
    config_file.write_text(yaml_content, encoding="utf-8")
    config = load_custom_provider_config(config_file)
    resolved_pool = resolve_pool_config(config, ProxyPoolType.RESIDENTIAL)

    custom_pool = attrs.evolve(
        resolved_pool,
        rotation=RotationConfig(
            sticky=StickyConfig(
                strategy="custom_unknown_strategy",  # type: ignore[arg-type]
            )
        ),
    )
    req = BuildRequest(
        pool_type=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        protocol=ProxyServerProtocol.HTTP,
        is_sticky=True,
    )
    proxy = build_proxy(config, custom_pool, req)
    assert proxy.host == "geo.iproyal.com"


def test_builder_resolve_endpoint_default_hosts_and_missing_host_errors(
    tmp_path: Path,
) -> None:
    """Test builder endpoint resolution via hosts['default'] and errors when host is missing or empty."""
    # 1. Resolving gateway host via hosts['default']
    yaml_default_hosts = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts: {default: default.gateway.com}
  ports: {default: 12321}
  auth_format:
    target: username
    param_order: []
pools:
  residential:
    supported_main_params: []
"""
    f1 = tmp_path / "default_hosts.yaml"
    f1.write_text(yaml_default_hosts, encoding="utf-8")
    p1 = RotatingProxyProvider.from_config(
        f1,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    assert p1.get_proxy().host == "default.gateway.com"

    # 2. Host is neither defined in hosts for requested protocol nor default host
    yaml_no_matching_host = """
name: custom_iproyal
supported_protocols: [http, socks5]
common:
  hosts: {socks5: socks.gateway.com}
  ports: {default: 12321}
  auth_format:
    target: username
    param_order: []
pools:
  residential:
    supported_main_params: []
"""
    f2 = tmp_path / "no_matching_host.yaml"
    f2.write_text(yaml_no_matching_host, encoding="utf-8")
    p2 = RotatingProxyProvider.from_config(
        f2,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    with pytest.raises(
        ConfigurationError,
        match="Host is not defined for provider 'custom_iproyal', pool 'residential'",
    ):
        p2.get_proxy(protocol=ProxyServerProtocol.HTTP)

    # 3. Host is empty string
    yaml_empty_host = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts: {http: ""}
  ports: {default: 12321}
  auth_format:
    target: username
    param_order: []
pools:
  residential:
    supported_main_params: []
"""
    f3 = tmp_path / "empty_host.yaml"
    f3.write_text(yaml_empty_host, encoding="utf-8")
    p3 = RotatingProxyProvider.from_config(
        f3,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    with pytest.raises(
        ConfigurationError,
        match="Host is not defined for provider 'custom_iproyal', pool 'residential'",
    ):
        p3.get_proxy()


def test_builder_resolve_endpoint_missing_port_raises_configuration_error(
    tmp_path: Path,
) -> None:
    """Test builder endpoint resolution raises ConfigurationError when no port is available."""
    yaml_no_port = """
name: custom_iproyal
supported_protocols: [http]
common:
  hosts: {default: geo.iproyal.com}
  ports: {}
  auth_format:
    target: username
    param_order: []
pools:
  residential:
    supported_main_params: []
"""
    config_file = tmp_path / "no_port.yaml"
    config_file.write_text(yaml_no_port, encoding="utf-8")
    provider = RotatingProxyProvider.from_config(
        config_file,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    with pytest.raises(
        ConfigurationError,
        match="No port available for protocol 'http' in provider 'custom_iproyal'",
    ):
        provider.get_proxy()


def test_get_proxy_ip_lock_without_sticky_raises_validation_error() -> None:
    """Test get_proxy with ip_lock=True but sticky=False raises ValidationError."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
    )
    with pytest.raises(
        ValidationError, match="Parameter 'ip_lock' requires 'sticky=True'"
    ):
        provider.get_proxy(sticky=False, ip_lock=True)


def test_get_proxy_ip_lock_unsupported_provider_strict_raises_unsupported_parameter_error() -> (
    None
):
    """Test ip_lock=True on unsupported provider in strict mode raises UnsupportedParameterError."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'ip_lock' is not supported by provider 'packetstream' for pool 'residential'",
    ):
        provider.get_proxy(sticky=True, ip_lock=True)


def test_get_proxy_ip_lock_unsupported_provider_soft_warns_and_returns_normal_sticky() -> (
    None
):
    """Test ip_lock=True on unsupported provider in soft mode warns and returns normal sticky."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        strict=False,
    )
    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameter 'ip_lock' is not supported by provider 'packetstream' for pool 'residential'",
    ):
        proxy = provider.get_proxy(sticky=True, ip_lock=True)

    url = str(proxy)
    assert "_session-" in url
    assert "_session_iplock" not in url


def test_get_proxy_ip_lock_lifetime_conflict_strict_raises_unsupported_parameter_error() -> (
    None
):
    """Test combining lifetime with ip_lock on provider declaring incompatible_with ip_lock raises error in strict mode."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameters 'lifetime' and 'ip_lock' cannot be used together for provider 'soax', pool 'residential'",
    ):
        provider.get_proxy(sticky=True, ip_lock=True, lifetime=10)


def test_get_proxy_ip_lock_lifetime_conflict_soft_warns_and_keeps_both() -> None:
    """Test combining lifetime with ip_lock in soft mode emits warning and keeps both parameters."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        strict=False,
    )
    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameters 'lifetime' and 'ip_lock' cannot be used together for provider 'soax', pool 'residential'",
    ):
        proxy = provider.get_proxy(sticky=True, ip_lock=True, lifetime=10)

    url = str(proxy)
    assert "-bind-node" in url
    assert "rotate-timed_600" in url


def test_param_relations_requires_strict_vs_soft() -> None:
    """Test missing requires dependency raises in strict mode and warns while keeping param in soft mode."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameter 'onerror' requires 'sticky' to be active for provider 'soax', pool 'residential'",
    ):
        provider.get_proxy(sticky=False, extra_params={"onerror": "fail"})

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameter 'onerror' requires 'sticky' to be active.*It will be used as-is",
    ):
        proxy = provider.get_proxy(
            sticky=False, extra_params={"onerror": "fail"}, strict=False
        )
    assert "onerror-fail" in str(proxy)


def test_param_relations_symmetric_incompatible_deduplicates_warning(
    tmp_path: "Path",
) -> None:
    """Test bidirectional incompatible_with raises once in strict mode and emits single warning in soft mode."""
    yaml_content = """
name: custom_oxylabs
supported_protocols: [http]
common:
  hosts: {default: pr.oxylabs.io}
  ports: {default: 7777}
  auth_format:
    target: username
    param_order: [user, country, a, b]
    main_params:
      user: {style: kv, key: customer}
      country: {style: kv}
    extra_params:
      a:
        style: kv
        incompatible_with: [b]
      b:
        style: kv
        incompatible_with: [a]
pools:
  residential:
    supported_main_params: [country]
    supported_extra_params: [a, b]
"""
    cfg_path = tmp_path / "sym_conflict.yaml"
    cfg_path.write_text(yaml_content, encoding="utf-8")

    provider = RotatingProxyProvider.from_config(
        cfg_path,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameters 'a' and 'b' cannot be used together",
    ):
        provider.get_proxy(extra_params={"a": "1", "b": "2"})

    import warnings

    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        proxy = provider.get_proxy(extra_params={"a": "1", "b": "2"}, strict=False)

    assert len(recorded) == 1
    assert issubclass(recorded[0].category, UnsupportedParameterWarning)
    assert "Parameters 'a' and 'b' cannot be used together" in str(recorded[0].message)
    assert "a-1-b-2" in str(proxy)


def test_param_relations_skips_param_without_rule_in_all_params() -> None:
    """Test _validate_param_relations safely skips active parameters lacking a rule entry."""
    cfg = load_provider_config(ProxyProviderName.PACKETSTREAM)
    pool = resolve_pool_config(cfg, ProxyPoolType.RESIDENTIAL)
    req = BuildRequest(
        pool_type=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        protocol=ProxyServerProtocol.HTTP,
        is_sticky=False,
    )
    _validate_param_relations(
        cfg, pool, req, {"unknown_param": "val"}, {"unknown_param"}
    )


@pytest.mark.parametrize("falsy_val", [False, None, "", 0])
def test_key_only_falsy_values_neither_trigger_relations_nor_emit_token(
    tmp_path: Path, falsy_val: object
) -> None:
    """Test KEY_ONLY flags with falsy values are skipped in both relation validation and token formatting."""
    yaml_content = """
name: custom_key_only_rel
supported_protocols: [http, socks5]
common:
  hosts: {default: gate.example.com}
  ports: {default: 1080}
  auth_format:
    target: username
    separator: "-"
    param_order: [user, udp]
    main_params:
      user: {style: value_only}
    extra_params:
      udp:
        style: key_only
        key: udp
        requires: [sticky, protocol:socks5]
pools:
  residential:
    supported_main_params: []
    supported_extra_params: [udp]
"""
    cfg_path = tmp_path / "custom_key_only_rel.yaml"
    cfg_path.write_text(yaml_content, encoding="utf-8")

    provider = RotatingProxyProvider.from_config(
        cfg_path,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    proxy = provider.get_proxy(
        protocol=ProxyServerProtocol.HTTP,
        sticky=False,
        extra_params={"udp": falsy_val},
    )
    assert proxy.username == "user1"


@pytest.mark.parametrize("bad_host", ["", "   ", 123])
def test_init_invalid_host_override_raises_validation_error(
    bad_host: object,
) -> None:
    """Test RotatingProxyProvider rejects empty or non-string host_override with ValidationError."""
    with pytest.raises(ValidationError, match="host_override"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.IPROYAL,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            host_override=bad_host,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("bad_extra", ["invalid", ["a"], 123])
def test_extra_params_non_mapping_raises_validation_error(
    bad_extra: object,
) -> None:
    """Test RotatingProxyProvider init and get_proxy reject non-mapping extra_params with ValidationError."""
    with pytest.raises(ValidationError, match="extra_params must be a mapping"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.IPROYAL,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            extra_params=bad_extra,  # type: ignore[arg-type]
        )

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    with pytest.raises(ValidationError, match="extra_params must be a mapping"):
        provider.get_proxy(extra_params=bad_extra)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad_strict", [None, "false", 1])
def test_strict_non_bool_raises_validation_error(bad_strict: object) -> None:
    """Test strict rejects non-bool values in RotatingProxyProvider and get_proxy."""
    with pytest.raises(ValidationError, match="strict must be a bool"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.IPROYAL,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            strict=bad_strict,  # type: ignore[arg-type]
        )

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
    )
    if bad_strict is not None:
        with pytest.raises(ValidationError, match="strict must be a bool"):
            provider.get_proxy(strict=bad_strict)  # type: ignore[arg-type]


def test_param_relations_evaluate_after_yaml_defaults_applied(tmp_path: Path) -> None:
    """Test requires and incompatible_with consider YAML default values before emitting credentials."""
    yaml_content = """
name: custom_default_rel
supported_protocols: [http]
common:
  hosts: {default: proxy.example.com}
  ports: {default: 8080}
  auth_format:
    target: username
    param_order: [user, base_mode, needs_base, conflicts_base]
    main_params:
      user: {style: value_only}
    extra_params:
      base_mode:
        style: kv
        default: standard
      needs_base:
        style: kv
        requires: [base_mode]
      conflicts_base:
        style: kv
        incompatible_with: [base_mode]
pools:
  residential:
    supported_extra_params: [base_mode, needs_base, conflicts_base]
"""
    cfg_path = tmp_path / "default_relations.yaml"
    cfg_path.write_text(yaml_content, encoding="utf-8")

    provider = RotatingProxyProvider.from_config(
        cfg_path,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="u",
        password="p",
        strict=True,
    )

    ok_proxy = provider.get_proxy(extra_params={"needs_base": "yes"})
    assert "base_mode-standard-needs_base-yes" in (ok_proxy.username or "")

    with pytest.raises(
        UnsupportedParameterError,
        match="Parameters 'conflicts_base' and 'base_mode' cannot be used together",
    ):
        provider.get_proxy(extra_params={"conflicts_base": "1"})

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameters 'conflicts_base' and 'base_mode' cannot be used together",
    ):
        lenient_proxy = provider.get_proxy(
            extra_params={"conflicts_base": "1"}, strict=False
        )
    assert "base_mode-standard-conflicts_base-1" in (lenient_proxy.username or "")
