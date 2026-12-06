#!/usr/bin/env python3
"""Provider configuration monitoring tool.

Performs multi-tier health checks on proxy providers defined in YAML assets:
1. L4/L7 Network Probe: DNS resolution, HTTP 407 response verification, and SOCKS5 handshake.
2. E2E Request Verification: Authenticated proxy requests when credentials are provided in secrets.
3. Documentation Drift Detection: Content hashing of provider documentation pages.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from enum import StrEnum
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import yaml
from prostor import (
    ProxyPoolType,
    ProxyProviderName,
    ProxyServerProtocol,
    RotatingProxyProvider,
)

# Version and constants to satisfy linting without magic numbers
VERSION = "1.1.0"
HTTP_STATUS_OK = 200
HTTP_STATUS_PROXY_AUTH_REQ = 407
SOCKS5_VERSION = 0x05
SOCKS5_HEADER_LEN = 2
MIN_DOC_TEXT_LEN = 50
DEFAULT_SOCKET_TIMEOUT = 5.0
DEFAULT_E2E_TIMEOUT = 12.0
DEFAULT_DOC_TIMEOUT = 10.0
DEFAULT_RETRY_COUNT = 3


class CheckStatus(StrEnum):
    """Status outcome of an individual health check."""

    PASS = "PASS"
    FAIL = "FAIL"
    WARN = "WARN"
    SKIP = "SKIP"


@dataclass(frozen=True)
class EndpointTarget:
    """Network endpoint target for probing.

    Attributes:
        provider: Provider name identifier.
        pool: Pool name (e.g., residential, datacenter).
        host: Hostname or IP address.
        port: Destination port number.
        protocol: Proxy protocol (http, https, socks5).
    """

    provider: str
    pool: str
    host: str
    port: int
    protocol: str


@dataclass(frozen=True)
class DocTarget:
    """Documentation page target for drift tracking.

    Attributes:
        provider: Provider name identifier.
        pool: Associated pool name, or 'general'.
        url: Full URL to the documentation page.
    """

    provider: str
    pool: str
    url: str


@dataclass
class CheckResult:
    """Result of an individual check operation.

    Attributes:
        category: Check category (network, e2e, doc_drift).
        provider: Provider identifier.
        target_repr: Human-readable target string.
        status: CheckStatus outcome.
        message: Descriptive summary of result.
        details: Optional additional diagnostic details.
    """

    category: str
    provider: str
    target_repr: str
    status: CheckStatus
    message: str
    details: str | None = None


@dataclass
class MonitoringSummary:
    """Aggregated monitoring run results.

    Attributes:
        results: List of all individual check results.
        updated_state: Mapping of documentation URLs to current content hashes.
    """

    results: list[CheckResult] = field(default_factory=list)
    updated_state: dict[str, str] = field(default_factory=dict)

    @property
    def has_failures(self) -> bool:
        """Return True if any check failed."""
        return any(r.status == CheckStatus.FAIL for r in self.results)

    @property
    def has_warnings(self) -> bool:
        """Return True if any check resulted in a warning (e.g. doc drift)."""
        return any(r.status == CheckStatus.WARN for r in self.results)


@dataclass(frozen=True)
class MonitoringConfig:
    """Configuration options for a monitoring run.

    Attributes:
        assets_dir: Directory containing YAML provider configs.
        state_file: JSON file path for documentation hashes.
        target_provider: Optional single provider filter.
        save_state: Whether to persist updated hashes.
        skip_docs: Whether to omit doc checks.
        skip_network: Whether to omit network probes.
    """

    assets_dir: Path
    state_file: Path
    target_provider: str | None = None
    save_state: bool = False
    skip_docs: bool = False
    skip_network: bool = False


class TextContentExtractor(HTMLParser):
    """HTML parser that extracts clean text content, excluding boilerplate and scripts."""

    def __init__(self) -> None:
        """Initialize parser state."""
        super().__init__()
        self._ignore_tags = {
            "script",
            "style",
            "noscript",
            "svg",
            "header",
            "footer",
            "nav",
        }
        self._tag_stack: list[str] = []
        self._pieces: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Track entering tags and filter ignored sections."""
        self._tag_stack.append(tag.lower())

    def handle_endtag(self, tag: str) -> None:
        """Track exiting tags."""
        tag_lower = tag.lower()
        if tag_lower in self._tag_stack:
            while self._tag_stack and self._tag_stack.pop() != tag_lower:
                pass

    def handle_data(self, data: str) -> None:
        """Collect text data if not inside ignored tags."""
        if any(ignored in self._tag_stack for ignored in self._ignore_tags):
            return
        cleaned = data.strip()
        if cleaned:
            self._pieces.append(cleaned)

    def get_text(self) -> str:
        """Return accumulated normalized text."""
        raw = " ".join(self._pieces)
        return re.sub(r"\s+", " ", raw).strip()


def _add_port_targets(
    pool_name: str,
    hosts: dict[str, Any],
    ports: dict[str, Any],
    protocols: list[str],
    callback: Any,
) -> None:
    """Helper to dispatch ports to callback for endpoint extraction."""
    explicit_protos = {
        str(proto_name).lower() for proto_name in ports if proto_name != "default"
    }
    if "default" in ports:
        default_port = int(ports["default"])
        for proto in protocols:
            if proto in explicit_protos:
                continue
            p_host = hosts.get(proto, hosts.get("default"))
            if p_host:
                callback(pool_name, p_host, default_port, proto)
    for proto_name, port_val in ports.items():
        if proto_name != "default":
            proto_str = str(proto_name).lower()
            p_host = hosts.get(proto_str, hosts.get("default"))
            if p_host:
                callback(pool_name, p_host, int(port_val), proto_str)


def _resolve_pool_network(
    pool_key: str,
    pools: dict[str, Any],
    common_hosts: dict[str, Any],
    common_ports: dict[str, Any],
    visited: set[str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Resolve effective hosts and ports for a pool following extends chain.

    Args:
        pool_key: Target pool identifier.
        pools: Mapping of pool configurations from YAML.
        common_hosts: Base hosts mapping from common section.
        common_ports: Base ports mapping from common section.
        visited: Visited pool keys to guard against cyclic extends.

    Returns:
        Tuple of merged (hosts_dict, ports_dict).
    """
    if visited is None:
        visited = set()
    if pool_key in visited:
        return dict(common_hosts), dict(common_ports)
    visited.add(pool_key)

    pool_val = pools.get(pool_key)
    if not isinstance(pool_val, dict):
        return dict(common_hosts), dict(common_ports)

    extends_key = pool_val.get("extends")
    if isinstance(extends_key, str) and extends_key in pools:
        base_hosts, base_ports = _resolve_pool_network(
            extends_key, pools, common_hosts, common_ports, visited
        )
    else:
        base_hosts, base_ports = dict(common_hosts), dict(common_ports)

    pool_hosts = {**base_hosts, **pool_val.get("hosts", {})}

    pool_ports = {**base_ports, **pool_val.get("ports", {})}
    return pool_hosts, pool_ports


def extract_endpoints_from_yaml(
    provider_name: str, data: dict[str, Any]
) -> list[EndpointTarget]:
    """Introspect YAML configuration to extract all defined endpoints.

    Args:
        provider_name: Name of the provider.
        data: Parsed YAML dictionary.

    Returns:
        Deduplicated list of EndpointTarget instances.
    """
    targets: list[EndpointTarget] = []
    seen: set[tuple[str, int, str]] = set()

    def add_target(pool_name: str, host: str, port: int, proto: str) -> None:
        key = (host, port, proto)
        if key not in seen:
            seen.add(key)
            targets.append(
                EndpointTarget(
                    provider=provider_name,
                    pool=pool_name,
                    host=host,
                    port=port,
                    protocol=proto,
                )
            )

    common = data.get("common", {})
    common_hosts = dict(common.get("hosts", {}))
    common_ports = common.get("ports", {})
    supported_protocols = [
        str(p).lower() for p in data.get("supported_protocols", ["http"])
    ]

    if common_hosts and common_ports:
        _add_port_targets(
            "common",
            common_hosts,
            common_ports,
            supported_protocols,
            add_target,
        )

    pools = data.get("pools", {})
    for pool_key, pool_val in pools.items():
        if not isinstance(pool_val, dict):
            continue
        pool_hosts, pool_ports = _resolve_pool_network(
            str(pool_key), pools, common_hosts, common_ports
        )
        if pool_hosts and pool_ports:
            _add_port_targets(
                str(pool_key),
                pool_hosts,
                pool_ports,
                supported_protocols,
                add_target,
            )

    return targets


def _parse_url_entries(
    provider_name: str, pool_name: str, raw_urls: Any
) -> list[DocTarget]:
    """Helper to parse raw url entries into DocTarget objects."""
    result: list[DocTarget] = []
    if isinstance(raw_urls, str) and raw_urls.strip():
        result.append(
            DocTarget(provider=provider_name, pool=pool_name, url=raw_urls.strip())
        )
    elif isinstance(raw_urls, list):
        for item in raw_urls:
            if isinstance(item, str) and item.strip():
                result.append(
                    DocTarget(provider=provider_name, pool=pool_name, url=item.strip())
                )
    return result


def extract_doc_targets_from_yaml(
    provider_name: str, data: dict[str, Any]
) -> list[DocTarget]:
    """Introspect YAML configuration to extract documentation URLs.

    Args:
        provider_name: Name of the provider.
        data: Parsed YAML dictionary.

    Returns:
        List of DocTarget instances.
    """
    targets: list[DocTarget] = []
    doc_urls = data.get("documentation", {}).get("urls")
    if not doc_urls:
        return targets

    if isinstance(doc_urls, dict):
        for pool_key, val in doc_urls.items():
            targets.extend(_parse_url_entries(provider_name, str(pool_key), val))
    else:
        targets.extend(_parse_url_entries(provider_name, "general", doc_urls))

    return targets


def _send_http_probe(
    host: str, port: int, timeout: float, *, use_tls: bool
) -> str | None:
    """Send HTTP probe request over raw or TLS socket and return status line."""
    with socket.create_connection((host, port), timeout=timeout) as raw_sock:
        sock: socket.socket
        if use_tls:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            sock = ctx.wrap_socket(raw_sock, server_hostname=host)
        else:
            sock = raw_sock

        with sock:
            request = (
                b"GET http://example.com/ HTTP/1.1\r\n"
                b"Host: example.com\r\n"
                b"Proxy-Authorization: Basic dXNlcjpwYXNz\r\n"
                b"Connection: close\r\n\r\n"
            )
            sock.sendall(request)
            response = sock.recv(512)
            if not response:
                return None
            return response.splitlines()[0].decode("latin-1", errors="replace")


def _probe_http(
    host: str, port: int, timeout: float, is_https: bool = False
) -> tuple[CheckStatus, str]:
    """Perform HTTP proxy probe expecting 407 Proxy Authentication Required."""
    modes = [True, False] if is_https else [False, True]
    status_line: str | None = None
    last_err: Exception | None = None

    for use_tls in modes:
        try:
            status_line = _send_http_probe(host, port, timeout, use_tls=use_tls)
            if status_line:
                break
        except (ssl.SSLError, OSError) as exc:
            last_err = exc

    if not status_line:
        if last_err:
            raise last_err
        return CheckStatus.WARN, "Empty response from proxy endpoint"

    if str(HTTP_STATUS_PROXY_AUTH_REQ) in status_line:
        return CheckStatus.PASS, f"Alive (expected 407 received: '{status_line}')"
    if any(code in status_line for code in ("200", "400", "401", "403")):
        return CheckStatus.PASS, f"Alive (responded: '{status_line}')"

    return CheckStatus.WARN, f"Unexpected HTTP status: '{status_line}'"


def _probe_socks5(host: str, port: int, timeout: float) -> tuple[CheckStatus, str]:
    """Perform SOCKS5 handshake probe."""
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.sendall(b"\x05\x01\x00")
        resp = sock.recv(SOCKS5_HEADER_LEN)
        if len(resp) >= SOCKS5_HEADER_LEN and resp[0] == SOCKS5_VERSION:
            return (
                CheckStatus.PASS,
                f"SOCKS5 daemon responsive (VER=5, METHOD={resp[1]})",
            )
        return CheckStatus.FAIL, f"Invalid SOCKS5 header: {resp!r}"


def probe_network_endpoint(
    target: EndpointTarget,
    retries: int = DEFAULT_RETRY_COUNT,
    timeout: float = DEFAULT_SOCKET_TIMEOUT,
) -> CheckResult:
    """Probe an endpoint using DNS, HTTP 407 check, or SOCKS5 handshake.

    Args:
        target: Target network endpoint.
        retries: Number of retry attempts on network timeout.
        timeout: Socket timeout in seconds.

    Returns:
        CheckResult indicating success, warning, or failure.
    """
    target_str = f"{target.protocol}://{target.host}:{target.port} ({target.pool})"

    try:
        if not socket.getaddrinfo(
            target.host, target.port, socket.AF_UNSPEC, socket.SOCK_STREAM
        ):
            return CheckResult(
                "network",
                target.provider,
                target_str,
                CheckStatus.FAIL,
                "DNS returned no addresses",
            )
    except socket.gaierror as exc:
        return CheckResult(
            "network",
            target.provider,
            target_str,
            CheckStatus.FAIL,
            f"DNS resolution failed: {exc}",
        )

    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            if target.protocol in ("http", "https"):
                status, msg = _probe_http(
                    target.host,
                    target.port,
                    timeout,
                    is_https=(target.protocol == "https"),
                )
            elif target.protocol == "socks5":
                status, msg = _probe_socks5(target.host, target.port, timeout)
            else:
                with socket.create_connection(
                    (target.host, target.port), timeout=timeout
                ):
                    status, msg = CheckStatus.PASS, "TCP connection succeeded"
            return CheckResult("network", target.provider, target_str, status, msg)
        except (TimeoutError, ConnectionRefusedError, OSError) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(attempt * 1.0)

    return CheckResult(
        "network",
        target.provider,
        target_str,
        CheckStatus.FAIL,
        f"Connection failed after {retries} attempts: {last_err}",
    )


def _parse_json_secret(
    raw_json: str, creds: dict[str, dict[str, dict[str, str]]]
) -> None:
    """Helper to parse PROXY_CREDENTIALS_JSON secret."""
    try:
        parsed = json.loads(raw_json)
        if isinstance(parsed, dict):
            for prov, pools in parsed.items():
                if isinstance(pools, dict):
                    creds.setdefault(prov.lower(), {})
                    for pool, pair in pools.items():
                        if (
                            isinstance(pair, dict)
                            and "username" in pair
                            and "password" in pair
                        ):
                            creds[prov.lower()][pool.lower()] = {
                                "username": str(pair["username"]),
                                "password": str(pair["password"]),
                            }
    except Exception as exc:
        print(f"[WARN] Failed to parse PROXY_CREDENTIALS_JSON: {exc}", file=sys.stderr)


_KNOWN_POOL_SUFFIXES = frozenset(
    {"residential", "mobile", "datacenter", "isp", "default"}
)
_EXPECTED_POOL_SPLIT_PARTS = 2


def _parse_env_vars(creds: dict[str, dict[str, dict[str, str]]]) -> None:
    """Helper to parse PROV_<NAME>_<POOL>_USER/PASS env variables."""
    for key, val in os.environ.items():
        if key.startswith("PROV_") and key.endswith("_USER"):
            prefix = key[5:-5].lower()
            pass_val = os.environ.get(f"PROV_{key[5:-5]}_PASSWORD")
            if not pass_val:
                continue

            parts = prefix.rsplit("_", 1)
            if (
                len(parts) == _EXPECTED_POOL_SPLIT_PARTS
                and parts[1] in _KNOWN_POOL_SUFFIXES
            ):
                prov, pool = parts
            else:
                prov, pool = prefix, "default"
            creds.setdefault(prov, {})
            creds[prov][pool] = {"username": val, "password": pass_val}


def load_credentials_mapping() -> dict[str, dict[str, dict[str, str]]]:
    """Load credentials from PROXY_CREDENTIALS_JSON or environment variables.

    Returns:
        Nested dictionary: {provider: {pool_name: {"username": ..., "password": ...}}}
    """
    creds: dict[str, dict[str, dict[str, str]]] = {}
    json_raw = os.environ.get("PROXY_CREDENTIALS_JSON")
    if json_raw:
        _parse_json_secret(json_raw, creds)
    _parse_env_vars(creds)
    return creds


def get_credentials_for_provider_pool(
    creds_map: dict[str, dict[str, dict[str, str]]], provider: str, pool: str
) -> dict[str, str] | None:
    """Retrieve credentials for a specific provider and pool.

    Args:
        creds_map: Mapping of parsed credentials.
        provider: Provider identifier.
        pool: Pool identifier.

    Returns:
        Dictionary with 'username' and 'password', or None if unavailable.
    """
    prov_dict = creds_map.get(provider.lower())
    if not prov_dict:
        return None
    return prov_dict.get(pool.lower()) or prov_dict.get("default")


def run_e2e_proxy_test(
    provider_name: str,
    pool_name: str,
    username: str,
    password: str,
    timeout: float = DEFAULT_E2E_TIMEOUT,
) -> CheckResult:
    """Execute live outbound HTTP test using the generated proxy string.

    Args:
        provider_name: Target provider name.
        pool_name: Target pool name.
        username: Auth username.
        password: Auth password.
        timeout: Request timeout in seconds.

    Returns:
        CheckResult indicating E2E test outcome.
    """
    target_str = f"{provider_name} [{pool_name}]"
    try:
        prov_enum = ProxyProviderName(provider_name)
        pool_enum = ProxyPoolType(pool_name)
    except ValueError:
        return CheckResult(
            "e2e",
            provider_name,
            target_str,
            CheckStatus.SKIP,
            "Skipped (unsupported enum in core library)",
        )

    try:
        provider = RotatingProxyProvider(
            provider_name=prov_enum,
            proxy_pool=pool_enum,
            username=username,
            password=password,
        )
        proxy_server = provider.get_proxy(protocol=ProxyServerProtocol.HTTP)

        proxy_handler = urllib.request.ProxyHandler(
            {"http": proxy_server.url, "https": proxy_server.url}
        )
        opener = urllib.request.build_opener(proxy_handler)
        req = urllib.request.Request(
            "https://httpbin.org/ip",
            headers={"User-Agent": "prostor-monitor/1.0"},
        )

        with opener.open(req, timeout=timeout) as response:
            if response.status == HTTP_STATUS_OK:
                body = response.read().decode("utf-8", errors="replace")
                ip = json.loads(body).get("origin", "unknown")
                return CheckResult(
                    "e2e",
                    provider_name,
                    target_str,
                    CheckStatus.PASS,
                    f"E2E Success (Egress IP: {ip})",
                )
            return CheckResult(
                "e2e",
                provider_name,
                target_str,
                CheckStatus.FAIL,
                f"E2E request returned HTTP status {response.status}",
            )

    except Exception as exc:
        return CheckResult(
            "e2e",
            provider_name,
            target_str,
            CheckStatus.FAIL,
            f"E2E test error: {exc}",
        )


def check_doc_drift(
    target: DocTarget,
    state: dict[str, str],
    timeout: float = DEFAULT_DOC_TIMEOUT,
) -> tuple[CheckResult, str | None]:
    """Fetch documentation page and evaluate content hash drift.

    Args:
        target: Target documentation URL.
        state: Known URL hash map from provider_state.json.
        timeout: Fetch timeout.

    Returns:
        Tuple of (CheckResult, new_hash_or_none).
    """
    target_str = f"{target.provider} ({target.pool}) -> {target.url}"
    req = urllib.request.Request(
        target.url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            content_type = resp.headers.get_content_charset("utf-8")
            html_data = resp.read().decode(content_type, errors="replace")

        extractor = TextContentExtractor()
        extractor.feed(html_data)
        text = extractor.get_text()

        if len(text) < MIN_DOC_TEXT_LEN:
            return (
                CheckResult(
                    "doc_drift",
                    target.provider,
                    target_str,
                    CheckStatus.WARN,
                    "Extracted text too short (possible Cloudflare challenge)",
                ),
                None,
            )

        current_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        known_hash = state.get(target.url)

        if known_hash is None:
            return (
                CheckResult(
                    "doc_drift",
                    target.provider,
                    target_str,
                    CheckStatus.PASS,
                    f"Initialized baseline hash ({current_hash[:8]}...)",
                ),
                current_hash,
            )

        if known_hash == current_hash:
            return (
                CheckResult(
                    "doc_drift",
                    target.provider,
                    target_str,
                    CheckStatus.PASS,
                    "Documentation unchanged",
                ),
                current_hash,
            )

        return (
            CheckResult(
                "doc_drift",
                target.provider,
                target_str,
                CheckStatus.WARN,
                f"Documentation modified! (Old: {known_hash[:8]}, New: {current_hash[:8]})",
            ),
            current_hash,
        )

    except urllib.error.HTTPError as exc:
        return (
            CheckResult(
                "doc_drift",
                target.provider,
                target_str,
                CheckStatus.FAIL,
                f"HTTP {exc.code} fetching documentation: {exc.reason}",
            ),
            None,
        )
    except Exception as exc:
        return (
            CheckResult(
                "doc_drift",
                target.provider,
                target_str,
                CheckStatus.FAIL,
                f"Error checking documentation: {exc}",
            ),
            None,
        )


def generate_markdown_issue_body(summary: MonitoringSummary) -> str:
    """Generate markdown formatted text for a GitHub Issue report.

    Args:
        summary: Aggregated check results.

    Returns:
        Markdown string.
    """
    lines: list[str] = [
        "## 🚨 Provider Configuration Health Alert",
        "",
        "The automated provider monitor detected anomalies in proxy configurations or documentation.",
        "",
        "| Category | Provider | Target | Status | Details |",
        "| :--- | :--- | :--- | :---: | :--- |",
    ]

    icons = {
        CheckStatus.PASS: "✅",
        CheckStatus.FAIL: "❌",
        CheckStatus.WARN: "⚠️",
        CheckStatus.SKIP: "⏭️",
    }

    for res in summary.results:
        if res.status in (CheckStatus.FAIL, CheckStatus.WARN):
            icon = icons.get(res.status, "")
            lines.append(
                f"| `{res.category}` | **{res.provider}** | `{res.target_repr}` | {icon} {res.status} | {res.message} |"
            )

    lines.extend(
        [
            "",
            "### Recommended Actions",
            "- [ ] Review the reported endpoint or documentation URL above.",
            "- [ ] If endpoints changed: update `src/prostor/assets/providers/<provider>.yaml`.",
            "- [ ] If documentation changed: check if parameter formats, prefix, or separators evolved.",
            "- [ ] Run `python scripts/check_providers.py --save-state` after updating.",
            "",
            "*(This issue was generated automatically by the Provider Monitoring Workflow)*",
        ]
    )

    return "\n".join(lines)


@dataclass
class CheckContext:
    """Shared execution context for check execution.

    Attributes:
        cfg: Monitoring configuration.
        known_state: Known URL hash map.
        creds_map: Loaded credentials mapping.
        summary: Aggregated monitoring summary.
    """

    cfg: MonitoringConfig
    known_state: dict[str, str]
    creds_map: dict[str, dict[str, dict[str, str]]]
    summary: MonitoringSummary


def _check_single_provider(
    prov_name: str,
    data: dict[str, Any],
    ctx: CheckContext,
) -> None:
    """Run all check phases on a single provider config."""
    if not ctx.cfg.skip_network:
        for ep in extract_endpoints_from_yaml(prov_name, data):
            ctx.summary.results.append(probe_network_endpoint(ep))

    pools_dict = data.get("pools", {})
    pool_keys = list(pools_dict.keys()) if pools_dict else ["residential"]
    for pool_name in pool_keys:
        creds = get_credentials_for_provider_pool(
            ctx.creds_map, prov_name, str(pool_name)
        )
        if creds:
            ctx.summary.results.append(
                run_e2e_proxy_test(
                    provider_name=prov_name,
                    pool_name=str(pool_name),
                    username=creds["username"],
                    password=creds["password"],
                )
            )

    if not ctx.cfg.skip_docs:
        for dt in extract_doc_targets_from_yaml(prov_name, data):
            res, new_hash = check_doc_drift(dt, ctx.known_state)
            ctx.summary.results.append(res)
            if new_hash:
                ctx.summary.updated_state[dt.url] = new_hash
            elif dt.url in ctx.known_state:
                ctx.summary.updated_state[dt.url] = ctx.known_state[dt.url]


def run_monitoring(cfg: MonitoringConfig) -> MonitoringSummary:
    """Run full monitoring pipeline across provider assets according to config.

    Args:
        cfg: MonitoringConfig instance.

    Returns:
        MonitoringSummary containing all results.
    """
    summary = MonitoringSummary()
    known_state: dict[str, str] = {}
    if cfg.state_file.exists():
        try:
            with open(cfg.state_file, encoding="utf-8") as f:
                known_state = json.load(f)
        except Exception as exc:
            print(
                f"[WARN] Could not load state file {cfg.state_file}: {exc}",
                file=sys.stderr,
            )

    creds_map = load_credentials_mapping()
    ctx = CheckContext(
        cfg=cfg,
        known_state=known_state,
        creds_map=creds_map,
        summary=summary,
    )

    yaml_files = sorted(cfg.assets_dir.glob("*.yaml"))

    for yf in yaml_files:
        prov_name = yf.stem.lower()
        if cfg.target_provider and prov_name != cfg.target_provider.lower():
            continue

        try:
            with open(yf, encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except Exception as exc:
            summary.results.append(
                CheckResult(
                    "config",
                    prov_name,
                    yf.name,
                    CheckStatus.FAIL,
                    f"YAML parse error: {exc}",
                )
            )
            continue

        if isinstance(data, dict):
            _check_single_provider(prov_name, data, ctx)
        else:
            summary.results.append(
                CheckResult(
                    "config",
                    prov_name,
                    yf.name,
                    CheckStatus.FAIL,
                    "Invalid YAML structure: expected dictionary root",
                )
            )

    if cfg.save_state and summary.updated_state:
        merged_state = {**known_state, **summary.updated_state}
        cfg.state_file.parent.mkdir(parents=True, exist_ok=True)
        with open(cfg.state_file, "w", encoding="utf-8") as f:
            json.dump(merged_state, f, indent=2, sort_keys=True)
            f.write("\n")
        print(f"[INFO] Persisted documentation state to {cfg.state_file}")

    return summary


def main() -> int:
    """CLI entry point for provider monitoring runner."""
    parser = argparse.ArgumentParser(
        description="Proxy Provider Configuration & Health Monitor"
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s v{VERSION}",
    )
    parser.add_argument(
        "--provider",
        type=str,
        default=None,
        help="Target single provider to check (default: all)",
    )
    parser.add_argument(
        "--assets-dir",
        type=Path,
        default=Path("src/prostor/assets/providers"),
        help="Path to YAML provider configurations",
    )
    parser.add_argument(
        "--state-file",
        type=Path,
        default=Path(".github/provider_state.json"),
        help="Path to JSON state file with documentation hashes",
    )
    parser.add_argument(
        "--save-state",
        action="store_true",
        help="Persist updated documentation hashes to state file",
    )
    parser.add_argument(
        "--skip-docs",
        action="store_true",
        help="Skip documentation drift checks",
    )
    parser.add_argument(
        "--skip-network",
        action="store_true",
        help="Skip network probes",
    )
    parser.add_argument(
        "--output-issue-body",
        type=Path,
        default=None,
        help="Path to file where markdown GitHub Issue body will be written on failures",
    )

    args = parser.parse_args()
    cfg = MonitoringConfig(
        assets_dir=args.assets_dir,
        state_file=args.state_file,
        target_provider=args.provider,
        save_state=args.save_state,
        skip_docs=args.skip_docs,
        skip_network=args.skip_network,
    )

    print(
        f"=== Starting Provider Health Monitoring v{VERSION} [Assets: {cfg.assets_dir}] ==="
    )
    summary = run_monitoring(cfg)

    print("\n--- Results Summary ---")
    pass_cnt = sum(1 for r in summary.results if r.status == CheckStatus.PASS)
    warn_cnt = sum(1 for r in summary.results if r.status == CheckStatus.WARN)
    fail_cnt = sum(1 for r in summary.results if r.status == CheckStatus.FAIL)
    skip_cnt = sum(1 for r in summary.results if r.status == CheckStatus.SKIP)

    for r in summary.results:
        print(
            f"[{r.status:4}] {r.category:9} | {r.provider:12} | {r.target_repr} -> {r.message}"
        )

    print(
        f"\nSummary: {pass_cnt} PASSED, {warn_cnt} WARNINGS, {fail_cnt} FAILED, {skip_cnt} SKIPPED"
    )

    if args.output_issue_body and (summary.has_failures or summary.has_warnings):
        args.output_issue_body.parent.mkdir(parents=True, exist_ok=True)
        markdown = generate_markdown_issue_body(summary)
        with open(args.output_issue_body, "w", encoding="utf-8") as f:
            f.write(markdown)
        print(f"[INFO] Issue body written to {args.output_issue_body}")

    return 1 if summary.has_failures else 0


if __name__ == "__main__":
    sys.exit(main())
