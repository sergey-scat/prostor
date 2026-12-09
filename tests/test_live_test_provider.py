"""Unit tests for scripts/live_test_provider.py."""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

# Ensure project root is available in sys.path for importing scripts
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider
from prostor.config import load_provider_config, resolve_pool_config
from pytest_mock import MockerFixture
from scripts.live_test_provider import (
    CaseStatus,
    CheckKind,
    GeoProbeResult,
    LiveTestSpec,
    ProgressDisplay,
    ReferenceTargets,
    RunSettings,
    TrafficMetrics,
    _make_counting_stream_cls,
    async_main,
    build_test_plan,
    evaluate_geo_match,
    format_bytes,
    mask_proxy_url,
    mask_secret,
    parse_ipgeo_myip_link,
    parse_oxylabs_location,
    parse_plain_ip,
    render_console_report,
    render_json_report,
    render_markdown_report,
    resolve_credentials,
    run_test_suite,
    sanitize_error_text,
    save_report,
    select_target_url,
)


def test_build_test_plan_all_providers_and_pools_generates_valid_proxies() -> None:
    """Every active spec generated across all built-in providers must build a valid proxy."""
    refs = ReferenceTargets()
    for pname in ProxyProviderName:
        cfg = load_provider_config(pname)
        for pool in cfg.pools:
            provider = RotatingProxyProvider(pname, pool, username="u1", password="p1")
            resolved = resolve_pool_config(cfg, pool)
            specs = build_test_plan(provider, resolved, refs, max_wait=90.0)
            assert len(specs) > 0
            for spec in specs:
                if spec.skip_reason is not None:
                    continue
                if spec.sticky:
                    proxy = provider.get_sticky(
                        protocol=spec.protocol,
                        ip_lock=spec.ip_lock,
                        lifetime=spec.lifetime,
                        **spec.proxy_kwargs,
                    )
                else:
                    proxy = provider.get_proxy(
                        protocol=spec.protocol,
                        sticky=False,
                        **spec.proxy_kwargs,
                    )
                assert proxy.host
                assert proxy.port > 0


def test_build_test_plan_soax_without_username_skips_incompatible_ip_lock_1m() -> None:
    """SOAX residential allows empty username and skips ip_lock + lifetime combinations."""
    provider = RotatingProxyProvider(
        ProxyProviderName.SOAX,
        ProxyPoolType.RESIDENTIAL,
        username=None,
        password="secret",
    )
    resolved = resolve_pool_config(
        load_provider_config(ProxyProviderName.SOAX), ProxyPoolType.RESIDENTIAL
    )
    specs = build_test_plan(provider, resolved, ReferenceTargets(), max_wait=90.0)
    by_id = {s.test_id: s for s in specs}

    assert by_id["g3_sticky_min_lifetime"].skip_reason is None
    assert by_id["g3_sticky_min_lifetime"].wait_seconds == 12.0
    assert by_id["g5_sticky_ip_lock"].skip_reason is None
    assert by_id["g6_sticky_ip_lock_1m"].skip_reason is not None
    assert by_id["g10_all_main_ip_lock_1m"].skip_reason is not None


def test_build_test_plan_max_wait_threshold_skips_long_lifetime() -> None:
    """Specs whose wait duration exceeds max_wait must be marked SKIP."""
    provider = RotatingProxyProvider(
        ProxyProviderName.OXYLABS,
        ProxyPoolType.RESIDENTIAL,
        username="u1",
        password="p1",
    )
    resolved = resolve_pool_config(
        load_provider_config(ProxyProviderName.OXYLABS), ProxyPoolType.RESIDENTIAL
    )
    specs = build_test_plan(provider, resolved, ReferenceTargets(), max_wait=15.0)
    by_id = {s.test_id: s for s in specs}

    assert "exceeds --max-wait" in (by_id["g3_sticky_min_lifetime"].skip_reason or "")
    assert "exceeds --max-wait" in (by_id["g6_sticky_ip_lock_1m"].skip_reason or "")


def test_build_test_plan_webshare_datacenter_handles_sticky_range() -> None:
    """Webshare datacenter skips sticky without sticky_range and runs with it."""
    cfg = load_provider_config(ProxyProviderName.WEBSHARE)
    resolved = resolve_pool_config(cfg, ProxyPoolType.DATACENTER)

    no_range = RotatingProxyProvider(
        ProxyProviderName.WEBSHARE,
        ProxyPoolType.DATACENTER,
        username="u1",
        password="p1",
    )
    specs_no_range = {
        s.test_id: s
        for s in build_test_plan(no_range, resolved, ReferenceTargets(), max_wait=90.0)
    }
    assert specs_no_range["g2_sticky_default"].skip_reason is not None

    with_range = RotatingProxyProvider(
        ProxyProviderName.WEBSHARE,
        ProxyPoolType.DATACENTER,
        username="u1",
        password="p1",
        sticky_range=50,
    )
    specs_with_range = {
        s.test_id: s
        for s in build_test_plan(
            with_range, resolved, ReferenceTargets(), max_wait=90.0
        )
    }
    assert specs_with_range["g2_sticky_default"].skip_reason is None


def test_parse_ipgeo_myip_link_normalizes_all_fields() -> None:
    """Parser extracts IP, geo, ASN, HTTP version, and compression encoding."""
    payload = {
        "ip": "1.2.3.4",
        "asn": 701,
        "country": "us",
        "city": "New York",
        "continent": "NA",
        "zipCode": "10001",
        "region": "New York",
    }
    res = parse_ipgeo_myip_link(payload, "HTTP/2", "br")
    assert res.ip == "1.2.3.4"
    assert res.ip_version == 4
    assert res.country_code == "US"
    assert res.continent_code == "na"
    assert res.state == "New York"
    assert res.city == "New York"
    assert res.zip_code == "10001"
    assert res.asn == 701
    assert res.http_version == "HTTP/2"
    assert res.encoding == "br"


def test_parse_oxylabs_location_aggregates_providers_and_derives_continent() -> None:
    """Oxylabs multi-provider location payload aggregates fields and strips AS prefix."""
    payload = {
        "ip": "8.8.4.4",
        "providers": {
            "dbip": {
                "country": "US",
                "asn": "AS701",
                "city": "New York",
                "zip_code": "",
            },
            "maxmind": {
                "country": "US",
                "asn": "AS701",
                "city": "Brooklyn",
                "zip_code": "10001",
            },
        },
    }
    res = parse_oxylabs_location(payload, "HTTP/2", "gzip")
    assert res.ip == "8.8.4.4"
    assert res.ip_version == 4
    assert res.country_code == "US"
    assert res.continent_code == "na"
    assert "10001" in res.zips_all
    assert 701 in res.asns_all


@pytest.mark.parametrize(
    ("raw_text", "expected_ip", "expected_ver"),
    [
        ("203.0.113.10\n", "203.0.113.10", 4),
        ("2001:db8::1\n", "2001:db8::1", 6),
        ("not-an-ip", "not-an-ip", None),
        ("   ", "", None),
    ],
)
def test_parse_plain_ip_detects_ipv4_and_ipv6(
    raw_text: str, expected_ip: str, expected_ver: int | None
) -> None:
    """Plain IP parser trims whitespace and detects IP version."""
    res = parse_plain_ip(raw_text, "HTTP/1.1", None)
    assert res.ip == expected_ip
    assert res.ip_version == expected_ver


@pytest.mark.parametrize(
    ("expected", "probe_kwargs", "expected_status"),
    [
        (
            {
                "country": "US",
                "continent": "na",
                "state": "NY",
                "city": "New York",
                "zip_code": "10001",
                "asn": 701,
            },
            {
                "ip": "1.2.3.4",
                "ip_version": 4,
                "country_code": "US",
                "continent_code": "na",
                "state": "New York",
                "city": "New York",
                "zip_code": "10001",
                "asn": 701,
            },
            CaseStatus.PASS,
        ),
        (
            {"country": "US", "city": "New York", "zip_code": "10001"},
            {
                "ip": "1.2.3.4",
                "ip_version": 4,
                "country_code": "US",
                "city": "Brooklyn",
                "zip_code": "10002",
            },
            CaseStatus.WARN,
        ),
        (
            {"country": "US"},
            {"ip": "1.2.3.4", "ip_version": 4, "country_code": "DE"},
            CaseStatus.FAIL,
        ),
        (
            {"ip_version": 6},
            {"ip": "1.2.3.4", "ip_version": 4},
            CaseStatus.FAIL,
        ),
        (
            {"country": "US"},
            {"ip": "", "ip_version": None},
            CaseStatus.FAIL,
        ),
    ],
)
def test_evaluate_geo_match_returns_expected_status(
    expected: dict[str, Any],
    probe_kwargs: dict[str, Any],
    expected_status: CaseStatus,
) -> None:
    """Geo evaluator strictly checks country/continent/asn/ip_version and warns on city/zip drift."""
    probe = GeoProbeResult(**probe_kwargs)
    status, _, _ = evaluate_geo_match(expected, probe)
    assert status == expected_status


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, ""),
        ("abc", "***"),
        ("secret_pass", "se***ss"),
    ],
)
def test_mask_secret_redacts_sensitive_strings(raw: str | None, expected: str) -> None:
    """Short secrets are fully hidden and longer ones keep only outer chars."""
    assert mask_secret(raw) == expected


def test_mask_proxy_url_and_sanitize_error_text_redact_credentials() -> None:
    """Proxy URLs and raw credentials must be masked in diagnostic strings."""
    masked = mask_proxy_url("http://myuser123:mypassword99@pr.oxylabs.io:7777")
    assert "myuser123" not in masked
    assert "mypassword99" not in masked
    assert "pr.oxylabs.io:7777" in masked

    provider = RotatingProxyProvider(
        ProxyProviderName.OXYLABS,
        ProxyPoolType.RESIDENTIAL,
        username="secretuser",
        password="secretpassword",
    )
    sanitized = sanitize_error_text(
        "Failed via http://secretuser:secretpassword@pr.oxylabs.io:7777 for secretuser",
        provider,
    )
    assert "secretuser" not in sanitized
    assert "secretpassword" not in sanitized


@pytest.mark.parametrize(
    ("provider_name", "ip_version", "expected_url", "expected_parser"),
    [
        ("oxylabs", None, "https://ip.oxylabs.io/location", "oxylabs"),
        ("oxylabs", 4, "https://ip.oxylabs.io/", "plain"),
        ("oxylabs", 6, "https://ip.oxylabs.io/", "plain"),
        ("soax", None, "https://ipgeo.myip.link/", "ipgeo"),
        ("soax", 4, "https://ipv4.icanhazip.com/", "plain"),
        ("soax", 6, "https://ipv6.icanhazip.com/", "plain"),
    ],
)
def test_select_target_url_routes_oxylabs_and_ip_versions(
    provider_name: str,
    ip_version: int | None,
    expected_url: str,
    expected_parser: str,
) -> None:
    """Oxylabs routes to ip.oxylabs.io while other providers use myip.link and icanhazip."""
    url, parser = select_target_url(provider_name, ip_version)
    assert url == expected_url
    assert parser == expected_parser


def test_counting_stream_and_traffic_metrics_accumulate_bytes() -> None:
    """CountingNetworkStream and TrafficMetrics accurately tally TX/RX and HTTP/2 counts."""

    class FakeInnerStream:
        async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
            return b"hello-world"

        async def write(self, buffer: bytes, timeout: float | None = None) -> None:
            return None

        async def aclose(self) -> None:
            return None

        async def start_tls(self, *args: Any, **kwargs: Any) -> Any:
            return self

        def get_extra_info(self, info: str) -> Any:
            return None

    class BaseNetStream:
        pass

    fake_hc2 = SimpleNamespace(AsyncNetworkStream=BaseNetStream)
    stream_cls = _make_counting_stream_cls(fake_hc2)
    metrics = TrafficMetrics()
    wrapped = stream_cls(FakeInnerStream(), metrics)

    async def _exercise() -> None:
        await wrapped.write(b"12345")
        data = await wrapped.read(100)
        assert data == b"hello-world"
        tls_wrapped = await wrapped.start_tls(None)
        await tls_wrapped.write(b"abc")
        await tls_wrapped.aclose()

    asyncio.run(_exercise())
    assert metrics.tx_bytes == 8
    assert metrics.rx_bytes == 11
    assert metrics.total_bytes == 19
    assert "B" in format_bytes(500)
    assert "KiB" in format_bytes(2048)
    assert "MiB" in format_bytes(2 * 1024 * 1024)


def test_run_test_suite_verifies_rotation_sticky_and_expiry_with_mocked_probe(
    mocker: MockerFixture,
) -> None:
    """Test suite runner handles rotating, sticky, expiry, skip, and failures concurrently."""
    provider = RotatingProxyProvider(
        ProxyProviderName.SOAX,
        ProxyPoolType.RESIDENTIAL,
        username=None,
        password="secret",
    )
    specs = [
        LiveTestSpec(
            test_id="t_rot",
            group=1,
            name="Rotate",
            kind=CheckKind.ROTATING,
        ),
        LiveTestSpec(
            test_id="t_sticky",
            group=2,
            name="Sticky",
            kind=CheckKind.STICKY,
            sticky=True,
        ),
        LiveTestSpec(
            test_id="t_exp",
            group=3,
            name="Expire",
            kind=CheckKind.STICKY_EXPIRE,
            sticky=True,
            lifetime=timedelta(seconds=10),
            wait_seconds=0.01,
        ),
        LiveTestSpec(
            test_id="t_skip",
            group=5,
            name="Skip",
            kind=CheckKind.STICKY,
            skip_reason="unsupported",
        ),
    ]

    rot_ips = iter(["1.1.1.1", "2.2.2.2", "3.3.3.3"])
    exp_ips = iter(["5.5.5.5", "5.5.5.5", "6.6.6.6"])

    async def fake_probe(
        proxy: Any, expected_ip_version: int | None, ctx: Any
    ) -> GeoProbeResult:
        ctx.metrics.tx_bytes += 100
        ctx.metrics.rx_bytes += 200
        ctx.metrics.requests += 1
        ctx.metrics.http2_requests += 1
        ctx.metrics.compressed_requests += 1
        if "lifetime" in str(proxy.username) or "rotate-timed" in str(proxy.username):
            ip = next(exp_ips)
        elif proxy.sticky:
            ip = "4.4.4.4"
        else:
            ip = next(rot_ips)
        return GeoProbeResult(
            ip=ip,
            ip_version=4,
            country_code="US",
            http_version="HTTP/2",
            encoding="br",
        )

    mocker.patch("scripts.live_test_provider.probe_once", side_effect=fake_probe)
    report = asyncio.run(run_test_suite(provider, specs, RunSettings()))
    counts = report.count_by_status()

    assert counts[CaseStatus.PASS] == 3
    assert counts[CaseStatus.SKIP] == 1
    assert counts[CaseStatus.FAIL] == 0
    assert report.traffic.total_bytes > 0
    assert report.traffic.http2_requests == 9


def test_render_and_save_reports_creates_md_and_json(tmp_path: Path) -> None:
    """Console, Markdown, and JSON reports include summary and traffic details."""
    spec = LiveTestSpec(
        test_id="t1", group=1, name="Rotating HTTP", kind=CheckKind.ROTATING
    )
    provider = RotatingProxyProvider(
        ProxyProviderName.SOAX, ProxyPoolType.RESIDENTIAL, password="secret_value"
    )
    specs = [spec]

    async def _run() -> Any:
        return await run_test_suite(provider, specs, RunSettings())

    # Inject a failing probe via a clean direct LiveTestReport build via renderers
    from scripts.live_test_provider import CaseOutcome, LiveTestReport

    report = LiveTestReport(
        provider="soax",
        pool="residential",
        started_at="2026-12-09T00:00:00+00:00",
        finished_at="2026-12-09T00:00:05+00:00",
        duration_s=5.0,
        traffic=TrafficMetrics(
            tx_bytes=512,
            rx_bytes=1024,
            requests=3,
            http2_requests=3,
            compressed_requests=3,
        ),
        outcomes=[
            CaseOutcome(
                spec=spec,
                status=CaseStatus.PASS,
                summary="OK",
                ips=["1.1.1.1"],
                tx_bytes=512,
                rx_bytes=1024,
                duration_s=1.2,
                http_versions=["HTTP/2"],
                encodings=["br"],
            )
        ],
    )

    console_text = render_console_report(report)
    assert "soax [residential]" in console_text
    assert "Total 1.50 KiB" in console_text

    md_path = save_report(report, tmp_path / "report.md", "auto")
    json_path = save_report(report, tmp_path / "report.json", "auto")

    md_text = md_path.read_text(encoding="utf-8")
    assert "| 1 | Rotating HTTP | **PASS** |" in md_text
    assert render_markdown_report(report) == md_text

    parsed = json.loads(json_path.read_text(encoding="utf-8"))
    assert parsed["traffic"]["total_bytes"] == 1536
    assert parsed["summary"]["PASS"] == 1
    assert json.loads(render_json_report(report)) == parsed


def test_resolve_credentials_reads_env_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Credential resolver falls back to PROSTOR_* and PROV_* env vars."""
    monkeypatch.setenv("PROV_OXYLABS_RESIDENTIAL_USER", "env_user")
    monkeypatch.setenv("PROV_OXYLABS_RESIDENTIAL_PASSWORD", "env_pass")
    user, pwd = resolve_credentials("oxylabs", "residential", None, None)
    assert user == "env_user"
    assert pwd == "env_pass"


def test_async_main_handles_init_error_and_pass_exit_code(
    mocker: MockerFixture, tmp_path: Path
) -> None:
    """CLI returns exit code 2 on init failure and 0 when mocked suite passes."""
    mocker.patch(
        "scripts.live_test_provider._require_http_libs", return_value=(None, None)
    )
    bad_code = asyncio.run(async_main(["unknown_provider", "residential"]))
    assert bad_code == 2

    from scripts.live_test_provider import LiveTestReport

    ok_report = LiveTestReport(
        provider="soax",
        pool="residential",
        started_at="2026-12-09T00:00:00+00:00",
        finished_at="2026-12-09T00:00:01+00:00",
        duration_s=1.0,
        traffic=TrafficMetrics(),
        outcomes=[],
    )
    mocker.patch("scripts.live_test_provider.run_test_suite", return_value=ok_report)
    out_file = tmp_path / "out.json"
    ok_code = asyncio.run(
        async_main(["soax", "residential", "-p", "pass123", "-o", str(out_file)])
    )
    assert ok_code == 0
    assert out_file.exists()


def test_progress_display_renders_tty_and_non_tty_outputs(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """ProgressDisplay formats TTY bar in-place and prints per-test lines on non-TTY."""
    from scripts.live_test_provider import CaseOutcome

    metrics = TrafficMetrics(tx_bytes=512, rx_bytes=512)
    spec = LiveTestSpec(
        test_id="t1",
        group=1,
        name="Very Long Test Name Exceeding Thirty Two Characters",
        kind=CheckKind.ROTATING,
    )
    outcome = CaseOutcome(
        spec=spec, status=CaseStatus.PASS, summary="OK", duration_s=1.25
    )

    # Non-TTY branch
    monkeypatch.setattr(sys.stdout, "isatty", lambda: False)
    non_tty = ProgressDisplay(2, metrics, enabled=True)
    non_tty.on_start(spec.name)
    assert "..." in non_tty.format_bar()
    non_tty.on_finish(outcome)
    captured = capsys.readouterr()
    assert "[1/2] [PASS]" in captured.out

    # TTY branch
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    tty_disp = ProgressDisplay(2, metrics, enabled=True)
    tty_disp.on_start("Short Name")
    tty_disp.render_tty()
    tty_disp.on_finish(outcome)
    tty_disp.clear()
    tty_out = capsys.readouterr().out
    assert "1/2 ( 50%)" in tty_out
    assert "1.00 KiB" in tty_out
    assert "\r\x1b[K" in tty_out
