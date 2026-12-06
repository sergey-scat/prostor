"""Unit tests for the provider configuration and health monitoring runner."""

from __future__ import annotations

import socket
import sys
from pathlib import Path
from typing import Any

# Ensure project root is available in sys.path for importing scripts
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from pytest_mock import MockerFixture
from scripts.check_providers import (
    VERSION,
    CheckResult,
    CheckStatus,
    DocTarget,
    EndpointTarget,
    MonitoringSummary,
    check_doc_drift,
    extract_doc_targets_from_yaml,
    extract_endpoints_from_yaml,
    generate_markdown_issue_body,
    get_credentials_for_provider_pool,
    load_credentials_mapping,
    main,
    probe_network_endpoint,
)


def test_extract_endpoints_from_yaml_with_common_and_pools_returns_deduplicated_targets() -> (
    None
):
    """Test extracting endpoints correctly handles common default ports and pool overrides."""
    yaml_data: dict[str, Any] = {
        "supported_protocols": ["http", "socks5"],
        "common": {
            "hosts": {"default": "gate.example.com"},
            "ports": {"default": 8000, "socks5": 8001},
        },
        "pools": {
            "residential": {"ports": {"default": 8000}},
            "datacenter": {
                "hosts": {"default": "dc.example.com"},
                "ports": {"default": 9000},
            },
        },
    }
    targets = extract_endpoints_from_yaml("testprov", yaml_data)

    target_tuples = [(t.host, t.port, t.protocol, t.pool) for t in targets]
    assert ("gate.example.com", 8000, "http", "common") in target_tuples
    assert ("gate.example.com", 8000, "socks5", "common") not in target_tuples
    assert ("gate.example.com", 8001, "socks5", "common") in target_tuples
    assert ("dc.example.com", 9000, "http", "datacenter") in target_tuples
    assert ("dc.example.com", 8001, "socks5", "datacenter") in target_tuples


@pytest.mark.parametrize(
    ("doc_config", "expected_count"),
    [
        (
            {
                "residential": [
                    "https://example.com/docs/res1",
                    "https://example.com/docs/res2",
                ],
                "datacenter": "https://example.com/docs/dc",
            },
            3,
        ),
        (
            [
                "https://example.com/docs/item1",
                "https://example.com/docs/item2",
            ],
            2,
        ),
        ("https://example.com/docs/single", 1),
        (None, 0),
        ({}, 0),
    ],
)
def test_extract_doc_targets_from_yaml_supports_various_formats(
    doc_config: Any, expected_count: int
) -> None:
    """Test that extract_doc_targets_from_yaml parses dicts, lists, and strings."""
    data = {"documentation": {"urls": doc_config}} if doc_config is not None else {}
    targets = extract_doc_targets_from_yaml("testprov", data)
    assert len(targets) == expected_count


def test_probe_network_endpoint_when_dns_fails_returns_failure(
    mocker: MockerFixture,
) -> None:
    """Test network probe reports FAIL when DNS resolution fails."""
    mocker.patch(
        "socket.getaddrinfo",
        side_effect=socket.gaierror(-2, "Name or service not known"),
    )
    target = EndpointTarget(
        provider="dummy",
        pool="common",
        host="nonexistent.example.invalid",
        port=8080,
        protocol="http",
    )
    result = probe_network_endpoint(target, retries=1)
    assert result.status == CheckStatus.FAIL
    assert "DNS resolution failed" in result.message


def test_probe_network_endpoint_when_http_407_returned_returns_pass(
    mocker: MockerFixture,
) -> None:
    """Test HTTP probe detects valid proxy daemon when 407 status is returned."""
    mocker.patch(
        "socket.getaddrinfo",
        return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.2.3.4", 8080))],
    )

    mock_sock = mocker.MagicMock()
    mock_sock.__enter__.return_value = mock_sock
    mock_sock.recv.return_value = b"HTTP/1.1 407 Proxy Authentication Required\r\n\r\n"
    mocker.patch("socket.create_connection", return_value=mock_sock)

    target = EndpointTarget(
        provider="dummy",
        pool="common",
        host="proxy.example.com",
        port=8080,
        protocol="http",
    )
    result = probe_network_endpoint(target, retries=1)
    assert result.status == CheckStatus.PASS
    assert "expected 407" in result.message


def test_probe_network_endpoint_when_https_tls_returned_returns_pass(
    mocker: MockerFixture,
) -> None:
    """Test HTTPS probe detects valid proxy daemon when TLS wrapping is required."""
    mocker.patch(
        "socket.getaddrinfo",
        return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.2.3.4", 8443))],
    )

    mock_raw_sock = mocker.MagicMock()
    mock_raw_sock.__enter__.return_value = mock_raw_sock
    mocker.patch("socket.create_connection", return_value=mock_raw_sock)

    mock_tls_sock = mocker.MagicMock()
    mock_tls_sock.__enter__.return_value = mock_tls_sock
    mock_tls_sock.recv.return_value = (
        b"HTTP/1.1 407 Proxy Authentication Required\r\n\r\n"
    )

    mock_ctx = mocker.MagicMock()
    mock_ctx.wrap_socket.return_value = mock_tls_sock
    mocker.patch("ssl.create_default_context", return_value=mock_ctx)

    target = EndpointTarget(
        provider="dummy",
        pool="common",
        host="proxy.example.com",
        port=8443,
        protocol="https",
    )
    result = probe_network_endpoint(target, retries=1)
    assert result.status == CheckStatus.PASS
    assert "expected 407" in result.message


def test_probe_network_endpoint_when_socks5_handshake_succeeds_returns_pass(
    mocker: MockerFixture,
) -> None:
    """Test SOCKS5 probe passes when valid version 5 header is returned."""
    mocker.patch(
        "socket.getaddrinfo",
        return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.2.3.4", 1080))],
    )

    mock_sock = mocker.MagicMock()
    mock_sock.__enter__.return_value = mock_sock
    mock_sock.recv.return_value = b"\x05\x00"
    mocker.patch("socket.create_connection", return_value=mock_sock)

    target = EndpointTarget(
        provider="dummy",
        pool="common",
        host="socks.example.com",
        port=1080,
        protocol="socks5",
    )
    result = probe_network_endpoint(target, retries=1)
    assert result.status == CheckStatus.PASS
    assert "SOCKS5 daemon responsive" in result.message


def test_load_credentials_mapping_from_json_and_env_vars_resolves_correctly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test loading credentials from both JSON secret and environment variable formats."""
    monkeypatch.setenv(
        "PROXY_CREDENTIALS_JSON",
        '{"oxylabs": {"residential": {"username": "res_u", "password": "res_p"}}}',
    )
    monkeypatch.setenv("PROV_IPROYAL_USER", "roy_u")
    monkeypatch.setenv("PROV_IPROYAL_PASSWORD", "roy_p")
    monkeypatch.setenv("PROV_SMART_DATACENTER_USER", "smart_dc")
    monkeypatch.setenv("PROV_SMART_DATACENTER_PASSWORD", "smart_pass")

    creds_map = load_credentials_mapping()

    assert get_credentials_for_provider_pool(creds_map, "oxylabs", "residential") == {
        "username": "res_u",
        "password": "res_p",
    }
    assert get_credentials_for_provider_pool(creds_map, "iproyal", "residential") == {
        "username": "roy_u",
        "password": "roy_p",
    }
    assert get_credentials_for_provider_pool(creds_map, "smart", "datacenter") == {
        "username": "smart_dc",
        "password": "smart_pass",
    }
    assert get_credentials_for_provider_pool(creds_map, "unknown", "pool") is None


def test_check_doc_drift_when_content_modified_returns_warn_and_new_hash(
    mocker: MockerFixture,
) -> None:
    """Test doc drift detection reports WARN and new hash when content differs."""
    html_content = b"<html><body><article><h1>Proxy Guide</h1><p>Updated content here with sufficient length to pass length threshold.</p></article></body></html>"
    mock_resp = mocker.MagicMock()
    mock_resp.read.return_value = html_content
    mock_resp.headers.get_content_charset.return_value = "utf-8"
    mock_resp.__enter__.return_value = mock_resp
    mocker.patch("urllib.request.urlopen", return_value=mock_resp)

    target = DocTarget(
        provider="dummy",
        pool="residential",
        url="https://example.com/docs",
    )
    known_state = {"https://example.com/docs": "old_outdated_hash_value"}

    result, new_hash = check_doc_drift(target, known_state)
    assert result.status == CheckStatus.WARN
    assert "Documentation modified!" in result.message
    assert new_hash is not None
    assert new_hash != "old_outdated_hash_value"


def test_generate_markdown_issue_body_formats_failures_and_warnings_as_table() -> None:
    """Test generating GitHub Issue markdown body includes failures and warning rows."""
    summary = MonitoringSummary(
        results=[
            CheckResult(
                category="network",
                provider="oxylabs",
                target_repr="http://pr.oxylabs.io:7777",
                status=CheckStatus.FAIL,
                message="Connection timed out",
            ),
            CheckResult(
                category="doc_drift",
                provider="decodo",
                target_repr="https://help.decodo.com/docs/residential",
                status=CheckStatus.WARN,
                message="Documentation modified!",
            ),
            CheckResult(
                category="network",
                provider="iproyal",
                target_repr="http://geo.iproyal.com:12321",
                status=CheckStatus.PASS,
                message="Alive",
            ),
        ]
    )

    markdown = generate_markdown_issue_body(summary)
    assert "## 🚨 Provider Configuration Health Alert" in markdown
    assert "**oxylabs**" in markdown
    assert "Connection timed out" in markdown
    assert "**decodo**" in markdown
    assert "Documentation modified!" in markdown
    # Passed result should be omitted from alert body to keep it clean
    assert "**iproyal**" not in markdown


def test_extract_endpoints_from_yaml_inherits_common_ports_and_extends() -> None:
    """Test endpoint extraction inherits ports from common and extended ancestor pools."""
    # 1. Pool-specific hosts with ports defined only in common (e.g., Byteful)
    byteful_like: dict[str, Any] = {
        "supported_protocols": ["http", "socks5"],
        "common": {"ports": {"default": 8000}},
        "pools": {
            "residential": {"hosts": {"default": "res.example.com"}},
            "mobile": {"hosts": {"default": "mob.example.com"}},
        },
    }
    byteful_targets = extract_endpoints_from_yaml("byteful_like", byteful_like)
    byteful_tuples = {(t.host, t.port, t.protocol, t.pool) for t in byteful_targets}
    assert ("res.example.com", 8000, "http", "residential") in byteful_tuples
    assert ("res.example.com", 8000, "socks5", "residential") in byteful_tuples
    assert ("mob.example.com", 8000, "http", "mobile") in byteful_tuples
    assert ("mob.example.com", 8000, "socks5", "mobile") in byteful_tuples

    # 2. Pool inheriting ports via extends chain (e.g., Decodo/Oxylabs)
    extends_like: dict[str, Any] = {
        "supported_protocols": ["http"],
        "common": {
            "hosts": {"default": "gate.example.com"},
            "ports": {"default": 7000},
        },
        "pools": {
            "isp": {
                "hosts": {"default": "isp.example.com"},
                "ports": {"default": 10000},
            },
            "datacenter": {
                "extends": "isp",
                "hosts": {"default": "dc.example.com"},
            },
        },
    }
    extends_targets = extract_endpoints_from_yaml("extends_like", extends_like)
    extends_tuples = {(t.host, t.port, t.protocol, t.pool) for t in extends_targets}
    assert ("gate.example.com", 7000, "http", "common") in extends_tuples
    assert ("isp.example.com", 10000, "http", "isp") in extends_tuples
    assert ("dc.example.com", 10000, "http", "datacenter") in extends_tuples


def test_probe_network_endpoint_splits_lf_only_http_response(
    mocker: MockerFixture,
) -> None:
    """Test HTTP probe strips headers after LF-only newline separator."""
    mocker.patch(
        "socket.getaddrinfo",
        return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.2.3.4", 9999))],
    )
    mock_sock = mocker.MagicMock()
    mock_sock.__enter__.return_value = mock_sock
    mock_sock.recv.return_value = (
        b"HTTP/1.1 403 Forbidden\nx-error-code: Auth_301\n\nerrorMsg: denied"
    )
    mocker.patch("socket.create_connection", return_value=mock_sock)

    target = EndpointTarget(
        provider="iproyal",
        pool="residential",
        host="geo.iproyal.com",
        port=12321,
        protocol="http",
    )
    result = probe_network_endpoint(target, retries=1)
    assert result.status == CheckStatus.PASS
    assert "HTTP/1.1 403 Forbidden" in result.message
    assert "\n" not in result.message


def test_check_providers_version_flag(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test check_providers exposes VERSION v1.1.0 via constant and --version CLI flag."""
    assert VERSION == "1.1.0"
    monkeypatch.setattr(sys, "argv", ["check_providers.py", "--version"])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "v1.1.0" in captured.out


def test_parse_env_vars_supports_underscored_provider_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test _parse_env_vars handles provider names containing underscores."""
    monkeypatch.setenv("PROV_MY_CUSTOM_RESIDENTIAL_USER", "cust_u")
    monkeypatch.setenv("PROV_MY_CUSTOM_RESIDENTIAL_PASSWORD", "cust_p")
    monkeypatch.setenv("PROV_MY_OTHER_USER", "other_u")
    monkeypatch.setenv("PROV_MY_OTHER_PASSWORD", "other_p")

    creds_map = load_credentials_mapping()
    assert get_credentials_for_provider_pool(creds_map, "my_custom", "residential") == {
        "username": "cust_u",
        "password": "cust_p",
    }
    assert get_credentials_for_provider_pool(creds_map, "my_other", "residential") == {
        "username": "other_u",
        "password": "other_p",
    }


def test_run_monitoring_non_dict_yaml_records_failure(tmp_path: Path) -> None:
    """Test run_monitoring records CheckStatus.FAIL when YAML root is not a dictionary."""
    from scripts.check_providers import MonitoringConfig, run_monitoring

    assets_dir = tmp_path / "providers"
    assets_dir.mkdir()
    (assets_dir / "empty.yaml").write_text("- not-a-dict\n", encoding="utf-8")

    cfg = MonitoringConfig(
        assets_dir=assets_dir,
        state_file=tmp_path / "state.json",
        skip_docs=True,
        skip_network=True,
    )
    summary = run_monitoring(cfg)
    assert summary.has_failures is True
    assert len(summary.results) == 1
    assert summary.results[0].status == CheckStatus.FAIL
    assert "expected dictionary root" in summary.results[0].message
