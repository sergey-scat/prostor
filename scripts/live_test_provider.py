#!/usr/bin/env python3
"""Async live E2E verification tool for prostor proxy provider pools.

Generates a test suite directly from a provider's YAML specification and
``RotatingProxyProvider.capabilities``, executes requests concurrently over HTTP/2
with brotli/gzip compression via ``httpx2``, verifies rotation, sticky sessions,
lifetimes, ip_lock, geo/ASN/OS/IP-version targeting, and meters traffic usage.
"""

from __future__ import annotations

import argparse
import asyncio
import ipaddress
import json
import os
import re
import ssl
import sys
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit, urlunsplit

import pycountry
from prostor import (
    Continent,
    GeneratedProxy,
    OSType,
    ProxyPoolType,
    ProxyProviderName,
    ProxyServerProtocol,
    RotatingProxyProvider,
)
from prostor.config import (
    load_custom_provider_config,
    load_provider_config,
    resolve_pool_config,
)
from prostor.exceptions import ProxyBuilderError
from prostor.models import ParamRuleConfig, ResolvedPoolConfig, StickyStrategy

if TYPE_CHECKING:
    import httpx2

SCRIPT_VERSION = "1.0.0"

IPGEO_URL = "https://ipgeo.myip.link/"
IPV4_URL = "https://ipv4.icanhazip.com/"
IPV6_URL = "https://ipv6.icanhazip.com/"
OXYLABS_GEO_URL = "https://ip.oxylabs.io/location"
OXYLABS_IP_URL = "https://ip.oxylabs.io/"

DEFAULT_COUNTRIES: tuple[str, ...] = ("US", "DE", "GB")
DEFAULT_COUNTRY = "US"
DEFAULT_STATE = "NY"
DEFAULT_CITY = "New York"
DEFAULT_ZIP_CODE = "10001"
DEFAULT_ASN = 701

DEFAULT_CONCURRENCY = 6
DEFAULT_RETRIES = 2
DEFAULT_TIMEOUT = 20.0
DEFAULT_MAX_WAIT = 90.0
DEFAULT_ROTATION_SERIES = 3
DEFAULT_STICKY_SERIES = 3
EXPIRY_GRACE_SECONDS = 2.0
ONE_MINUTE_SECONDS = 60.0
FALLBACK_MIN_LIFETIME = timedelta(seconds=10)
FALLBACK_MAX_LIFETIME = timedelta(days=1)
HTTP_RETRY_STATUSES = frozenset({429, 502, 503, 504})
HTTP_OK_MIN = 200
HTTP_OK_MAX = 300
MIN_ROTATION_UNIQUE_IPS = 2
BYTES_PER_KIB = 1024
BYTES_PER_MIB = 1024 * 1024
IPV4_NUM = 4
IPV6_NUM = 6
MAX_KEY_VALUE_SPLIT = 2
MIN_MASK_LEN = 4
PROGRESS_BAR_WIDTH = 24
PROGRESS_TICK_SECONDS = 0.25
SPINNER_FRAMES: tuple[str, ...] = ("|", "/", "-", "\\")
MAX_ACTIVE_LABEL_LEN = 32

CONTINENT_COUNTRIES: dict[str, frozenset[str]] = {
    "af": frozenset(
        {
            "DZ",
            "AO",
            "BJ",
            "BW",
            "BF",
            "BI",
            "CV",
            "CM",
            "CF",
            "TD",
            "KM",
            "CG",
            "CD",
            "CI",
            "DJ",
            "EG",
            "GQ",
            "ER",
            "SZ",
            "ET",
            "GA",
            "GM",
            "GH",
            "GN",
            "GW",
            "KE",
            "LS",
            "LR",
            "LY",
            "MG",
            "MW",
            "ML",
            "MR",
            "MU",
            "YT",
            "MA",
            "MZ",
            "NA",
            "NE",
            "NG",
            "RE",
            "RW",
            "SH",
            "ST",
            "SN",
            "SC",
            "SL",
            "SO",
            "ZA",
            "SS",
            "SD",
            "TZ",
            "TG",
            "TN",
            "UG",
            "EH",
            "ZM",
            "ZW",
        }
    ),
    "an": frozenset({"AQ", "BV", "TF", "HM", "GS"}),
    "as": frozenset(
        {
            "AF",
            "AM",
            "AZ",
            "BH",
            "BD",
            "BT",
            "IO",
            "BN",
            "KH",
            "CN",
            "CX",
            "CC",
            "GE",
            "HK",
            "IN",
            "ID",
            "IR",
            "IQ",
            "IL",
            "JP",
            "JO",
            "KZ",
            "KP",
            "KR",
            "KW",
            "KG",
            "LA",
            "LB",
            "MO",
            "MY",
            "MV",
            "MN",
            "MM",
            "NP",
            "OM",
            "PK",
            "PS",
            "PH",
            "QA",
            "SA",
            "SG",
            "LK",
            "SY",
            "TW",
            "TJ",
            "TH",
            "TL",
            "TR",
            "TM",
            "AE",
            "UZ",
            "VN",
            "YE",
        }
    ),
    "eu": frozenset(
        {
            "AX",
            "AL",
            "AD",
            "AT",
            "BY",
            "BE",
            "BA",
            "BG",
            "HR",
            "CY",
            "CZ",
            "DK",
            "EE",
            "FO",
            "FI",
            "FR",
            "DE",
            "GI",
            "GR",
            "GG",
            "VA",
            "HU",
            "IS",
            "IE",
            "IM",
            "IT",
            "JE",
            "XK",
            "LV",
            "LI",
            "LT",
            "LU",
            "MT",
            "MD",
            "MC",
            "ME",
            "NL",
            "MK",
            "NO",
            "PL",
            "PT",
            "RO",
            "RU",
            "SM",
            "RS",
            "SK",
            "SI",
            "ES",
            "SJ",
            "SE",
            "CH",
            "UA",
            "GB",
        }
    ),
    "na": frozenset(
        {
            "AI",
            "AG",
            "AW",
            "BS",
            "BB",
            "BZ",
            "BM",
            "BQ",
            "CA",
            "KY",
            "CR",
            "CU",
            "CW",
            "DM",
            "DO",
            "SV",
            "GL",
            "GD",
            "GP",
            "GT",
            "HT",
            "HN",
            "JM",
            "MQ",
            "MX",
            "MS",
            "NI",
            "PA",
            "PM",
            "PR",
            "BL",
            "KN",
            "LC",
            "MF",
            "VC",
            "SX",
            "TT",
            "TC",
            "US",
            "VG",
            "VI",
        }
    ),
    "oc": frozenset(
        {
            "AS",
            "AU",
            "CK",
            "FJ",
            "PF",
            "GU",
            "KI",
            "MH",
            "FM",
            "NR",
            "NC",
            "NZ",
            "NU",
            "NF",
            "MP",
            "PW",
            "PG",
            "PN",
            "WS",
            "SB",
            "TK",
            "TO",
            "TV",
            "UM",
            "VU",
            "WF",
        }
    ),
    "sa": frozenset(
        {
            "AR",
            "BO",
            "BR",
            "CL",
            "CO",
            "EC",
            "FK",
            "GF",
            "GY",
            "PY",
            "PE",
            "SR",
            "UY",
            "VE",
        }
    ),
}
COUNTRY_TO_CONTINENT: dict[str, str] = {
    code: cont for cont, codes in CONTINENT_COUNTRIES.items() for code in codes
}


class CaseStatus(StrEnum):
    """Outcome status of an individual live test case."""

    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    SKIP = "SKIP"


class CheckKind(StrEnum):
    """Verification behavior expected for a test case."""

    ROTATING = "rotating"
    STICKY = "sticky"
    STICKY_EXPIRE = "sticky_expire"
    GEO = "geo"
    IP_VERSION = "ip_version"


@dataclass(frozen=True)
class ReferenceTargets:
    """Reference geo and ASN values used to build targeting test cases."""

    countries: tuple[str, ...] = DEFAULT_COUNTRIES
    state: str = DEFAULT_STATE
    city: str = DEFAULT_CITY
    zip_code: str = DEFAULT_ZIP_CODE
    asn: int = DEFAULT_ASN


@dataclass(frozen=True)
class RunSettings:
    """Execution settings controlling concurrency, retries, timeouts, and output."""

    concurrency: int = DEFAULT_CONCURRENCY
    retries: int = DEFAULT_RETRIES
    timeout: float = DEFAULT_TIMEOUT
    max_wait: float = DEFAULT_MAX_WAIT
    output_path: Path | None = None
    report_format: str = "auto"
    show_progress: bool = True


@dataclass
class TrafficMetrics:
    """Aggregated network traffic and protocol statistics."""

    tx_bytes: int = 0
    rx_bytes: int = 0
    requests: int = 0
    http2_requests: int = 0
    compressed_requests: int = 0
    mode: str = "wire"

    @property
    def total_bytes(self) -> int:
        """Return total transferred bytes (TX + RX)."""
        return self.tx_bytes + self.rx_bytes

    def record_response(
        self, response: httpx2.Response, *, fallback_tx: int = 0, fallback_rx: int = 0
    ) -> None:
        """Record HTTP protocol/compression counters and fallback bytes if in http mode."""
        self.requests += 1
        if response.http_version == "HTTP/2":
            self.http2_requests += 1
        if response.headers.get("content-encoding"):
            self.compressed_requests += 1
        if self.mode == "http":
            self.tx_bytes += fallback_tx
            self.rx_bytes += fallback_rx


@dataclass(frozen=True)
class GeoProbeResult:
    """Normalized response parsed from IP/geo lookup services."""

    ip: str
    ip_version: int | None
    country_code: str | None = None
    continent_code: str | None = None
    state: str | None = None
    city: str | None = None
    zip_code: str | None = None
    asn: int | None = None
    countries_all: frozenset[str] = field(default_factory=frozenset)
    cities_all: frozenset[str] = field(default_factory=frozenset)
    zips_all: frozenset[str] = field(default_factory=frozenset)
    asns_all: frozenset[int] = field(default_factory=frozenset)
    http_version: str = "HTTP/1.1"
    encoding: str | None = None


@dataclass(frozen=True)
class LiveTestSpec:
    """Declarative specification for a single live proxy test case."""

    test_id: str
    group: int
    name: str
    kind: CheckKind
    protocol: ProxyServerProtocol | None = None
    sticky: bool = False
    ip_lock: bool = False
    lifetime: timedelta | str | None = None
    proxy_kwargs: dict[str, Any] = field(default_factory=dict)
    expected_geo: dict[str, Any] = field(default_factory=dict)
    expected_ip_version: int | None = None
    wait_seconds: float | None = None
    skip_reason: str | None = None
    verify_rotation: bool = False


@dataclass
class CaseOutcome:
    """Execution result for a single LiveTestSpec."""

    spec: LiveTestSpec
    status: CaseStatus
    summary: str
    details: str = ""
    ips: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    tx_bytes: int = 0
    rx_bytes: int = 0
    duration_s: float = 0.0
    http_versions: list[str] = field(default_factory=list)
    encodings: list[str] = field(default_factory=list)


@dataclass
class LiveTestReport:
    """Complete live test execution report."""

    provider: str
    pool: str
    started_at: str
    finished_at: str
    duration_s: float
    traffic: TrafficMetrics
    outcomes: list[CaseOutcome]

    def count_by_status(self) -> dict[CaseStatus, int]:
        """Return counts grouped by CaseStatus."""
        counts = {status: 0 for status in CaseStatus}
        for outcome in self.outcomes:
            counts[outcome.status] += 1
        return counts


def _require_http_libs() -> tuple[Any, Any]:
    """Import httpx2 and httpcore2 lazily so unit tests run without live-test extras."""
    try:
        import httpcore2 as hc2
        import httpx2 as hx2
    except ImportError as err:
        raise RuntimeError(
            "httpx2/httpcore2 not installed. Run with: "
            "uv run --group live-test python scripts/live_test_provider.py ..."
        ) from err
    return hx2, hc2


def _make_counting_stream_cls(hc2: Any) -> type[Any]:
    """Build CountingNetworkStream subclassing httpcore2.AsyncNetworkStream."""

    class CountingNetworkStream(hc2.AsyncNetworkStream):
        """Stream wrapper counting exact bytes read from and written to the socket."""

        def __init__(self, inner: Any, metrics: TrafficMetrics) -> None:
            self._inner = inner
            self._metrics = metrics

        async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
            """Read bytes and accumulate RX byte count."""
            data = await self._inner.read(max_bytes, timeout=timeout)
            self._metrics.rx_bytes += len(data)
            return data

        async def write(self, buffer: bytes, timeout: float | None = None) -> None:
            """Accumulate TX byte count and write bytes."""
            self._metrics.tx_bytes += len(buffer)
            await self._inner.write(buffer, timeout=timeout)

        async def aclose(self) -> None:
            """Close underlying stream."""
            await self._inner.aclose()

        async def start_tls(
            self,
            ssl_context: ssl.SSLContext,
            server_hostname: str | None = None,
            timeout: float | None = None,
        ) -> Any:
            """Upgrade stream to TLS and keep counting wrapped I/O."""
            tls_stream = await self._inner.start_tls(
                ssl_context, server_hostname=server_hostname, timeout=timeout
            )
            return CountingNetworkStream(tls_stream, self._metrics)

        def get_extra_info(self, info: str) -> Any:
            """Forward metadata lookup to underlying stream."""
            return self._inner.get_extra_info(info)

    return CountingNetworkStream


def _create_counting_backend(hc2: Any, metrics: TrafficMetrics) -> Any:
    """Create an httpcore2 AsyncNetworkBackend that meters socket TX/RX bytes."""
    stream_cls = _make_counting_stream_cls(hc2)

    class CountingNetworkBackend(hc2.AsyncNetworkBackend):
        """Network backend delegating to AnyIOBackend and wrapping streams."""

        def __init__(self) -> None:
            self._inner = hc2.AnyIOBackend()

        async def connect_tcp(
            self,
            host: str,
            port: int,
            timeout: float | None = None,
            local_address: str | None = None,
            socket_options: Iterable[Any] | None = None,
        ) -> Any:
            """Connect over TCP and wrap the resulting stream."""
            stream = await self._inner.connect_tcp(
                host,
                port,
                timeout=timeout,
                local_address=local_address,
                socket_options=socket_options,
            )
            return stream_cls(stream, metrics)

        async def connect_unix_socket(
            self,
            path: str,
            timeout: float | None = None,
            socket_options: Iterable[Any] | None = None,
        ) -> Any:
            """Connect over Unix domain socket and wrap the resulting stream."""
            stream = await self._inner.connect_unix_socket(
                path, timeout=timeout, socket_options=socket_options
            )
            return stream_cls(stream, metrics)

        async def sleep(self, seconds: float) -> None:
            """Sleep asynchronously via AnyIOBackend."""
            await self._inner.sleep(seconds)

    return CountingNetworkBackend()


def build_counting_client(
    proxy_url: str, timeout: float, metrics: TrafficMetrics
) -> httpx2.AsyncClient:
    """Create a fresh httpx2.AsyncClient with HTTP/2, compression, and traffic metering."""
    hx2, hc2 = _require_http_libs()
    transport = hx2.AsyncHTTPTransport(proxy=proxy_url, http2=True)
    pool = getattr(transport, "_pool", None)
    if pool is not None and hasattr(pool, "_network_backend"):
        pool._network_backend = _create_counting_backend(hc2, metrics)
    else:
        metrics.mode = "http"

    return hx2.AsyncClient(
        transport=transport,
        http2=True,
        timeout=timeout,
        follow_redirects=True,
        headers={
            "Accept-Encoding": "br, gzip, deflate",
            "Accept": "application/json, text/plain;q=0.9, */*;q=0.8",
            "User-Agent": f"prostor-live-test/{SCRIPT_VERSION}",
        },
    )


def mask_secret(value: str | None) -> str:
    """Mask sensitive credential strings while keeping minimal diagnostic visibility."""
    if not value:
        return ""
    if len(value) <= MIN_MASK_LEN:
        return "***"
    return f"{value[:2]}***{value[-2:]}"


def mask_proxy_url(proxy_url: str) -> str:
    """Mask username and password inside a proxy URL."""
    parsed = urlsplit(proxy_url)
    if not parsed.hostname:
        return proxy_url
    host_port = f"{parsed.hostname}:{parsed.port}" if parsed.port else parsed.hostname
    if parsed.username is None and parsed.password is None:
        return proxy_url
    user_part = mask_secret(parsed.username)
    pass_part = (
        f":{mask_secret(parsed.password)}" if parsed.password is not None else ""
    )
    return urlunsplit(
        (parsed.scheme, f"{user_part}{pass_part}@{host_port}", parsed.path, "", "")
    )


def sanitize_error_text(text: str, provider: RotatingProxyProvider) -> str:
    """Redact credentials and raw proxy URLs from error strings."""
    cleaned = text
    for secret in (provider.username, provider.password):
        if secret:
            cleaned = cleaned.replace(secret, mask_secret(secret))
    return re.sub(
        r"(https?|socks5h?)://[^\s\"']+", lambda m: mask_proxy_url(m.group(0)), cleaned
    )


def format_bytes(num_bytes: int) -> str:
    """Format byte count into human-readable string."""
    if num_bytes < BYTES_PER_KIB:
        return f"{num_bytes} B"
    if num_bytes < BYTES_PER_MIB:
        return f"{num_bytes / BYTES_PER_KIB:.2f} KiB ({num_bytes} B)"
    return f"{num_bytes / BYTES_PER_MIB:.2f} MiB ({num_bytes} B)"


def _detect_ip_version(ip_str: str) -> int | None:
    """Return 4 or 6 for a valid IP address string, else None."""
    try:
        return ipaddress.ip_address(ip_str.strip()).version
    except ValueError:
        return None


def _parse_asn_value(raw: Any) -> int | None:
    """Parse ASN from int or string like 'AS137409' or '137409'."""
    if raw is None:
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    text = str(raw).strip().upper()
    if text.startswith("AS"):
        text = text[2:].strip()
    if text.isdigit():
        val = int(text)
        return val if val > 0 else None
    return None


def _derive_continent(country_code: str | None) -> str | None:
    """Derive lowercase two-letter continent code from ISO alpha-2 country code."""
    if not country_code:
        return None
    return COUNTRY_TO_CONTINENT.get(country_code.strip().upper())


def parse_ipgeo_myip_link(
    data: dict[str, Any], http_version: str, encoding: str | None
) -> GeoProbeResult:
    """Parse response payload from https://ipgeo.myip.link/."""
    ip = str(data.get("ip", "")).strip()
    country_raw = data.get("country")
    country = str(country_raw).strip().upper() if country_raw else None
    continent_raw = data.get("continent")
    continent = (
        str(continent_raw).strip().lower()
        if continent_raw
        else _derive_continent(country)
    )
    state_raw = data.get("region") or data.get("regionCode")
    city_raw = data.get("city")
    zip_raw = data.get("zipCode") or data.get("zip")
    asn = _parse_asn_value(data.get("asn"))
    return GeoProbeResult(
        ip=ip,
        ip_version=_detect_ip_version(ip),
        country_code=country,
        continent_code=continent,
        state=str(state_raw).strip() if state_raw else None,
        city=str(city_raw).strip() if city_raw else None,
        zip_code=str(zip_raw).strip() if zip_raw else None,
        asn=asn,
        countries_all=frozenset({country}) if country else frozenset(),
        cities_all=frozenset({str(city_raw).strip()}) if city_raw else frozenset(),
        zips_all=frozenset({str(zip_raw).strip()}) if zip_raw else frozenset(),
        asns_all=frozenset({asn}) if asn is not None else frozenset(),
        http_version=http_version,
        encoding=encoding,
    )


def parse_oxylabs_location(
    data: dict[str, Any], http_version: str, encoding: str | None
) -> GeoProbeResult:
    """Parse multi-provider response payload from https://ip.oxylabs.io/location."""
    ip = str(data.get("ip", "")).strip()
    providers = data.get("providers")
    entries = list(providers.values()) if isinstance(providers, dict) else [data]

    countries: list[str] = []
    cities: list[str] = []
    zips: list[str] = []
    asns: list[int] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if entry.get("country"):
            countries.append(str(entry["country"]).strip().upper())
        if entry.get("city"):
            cities.append(str(entry["city"]).strip())
        if entry.get("zip_code"):
            zips.append(str(entry["zip_code"]).strip())
        parsed_asn = _parse_asn_value(entry.get("asn"))
        if parsed_asn is not None:
            asns.append(parsed_asn)

    primary_country = countries[0] if countries else None
    return GeoProbeResult(
        ip=ip,
        ip_version=_detect_ip_version(ip),
        country_code=primary_country,
        continent_code=_derive_continent(primary_country),
        state=None,
        city=cities[0] if cities else None,
        zip_code=zips[0] if zips else None,
        asn=asns[0] if asns else None,
        countries_all=frozenset(countries),
        cities_all=frozenset(cities),
        zips_all=frozenset(zips),
        asns_all=frozenset(asns),
        http_version=http_version,
        encoding=encoding,
    )


def parse_plain_ip(
    text: str, http_version: str, encoding: str | None
) -> GeoProbeResult:
    """Parse plain-text IP response from icanhazip.com or ip.oxylabs.io."""
    ip = text.strip().splitlines()[0].strip() if text.strip() else ""
    return GeoProbeResult(
        ip=ip,
        ip_version=_detect_ip_version(ip),
        http_version=http_version,
        encoding=encoding,
    )


def _normalize_text(value: str) -> str:
    """Normalize geo text tokens for tolerant comparison."""
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _state_variants(country_code: str, state_input: str) -> set[str]:
    """Return normalized code and name variants for a country subdivision."""
    variants = {_normalize_text(state_input)}
    try:
        subdivisions = (
            pycountry.subdivisions.get(country_code=country_code.upper()) or []
        )
        needle = state_input.strip().lower()
        for sub in subdivisions:
            short = sub.code.split("-")[-1].lower()
            if needle in {sub.code.lower(), short, sub.name.lower()}:
                variants.add(_normalize_text(sub.name))
                variants.add(_normalize_text(short))
    except Exception:
        pass
    return {v for v in variants if v}


def _check_geo_country_continent_asn(
    expected: dict[str, Any], probe: GeoProbeResult, failures: list[str]
) -> None:
    """Validate strict geo attributes: country, continent, asn, ip_version."""
    if "country" in expected:
        exp_country = str(expected["country"]).upper()
        observed = probe.countries_all or (
            {probe.country_code} if probe.country_code else set()
        )
        if exp_country not in observed:
            failures.append(
                f"country expected {exp_country}, got {sorted(observed) or 'none'}"
            )

    if "continent" in expected:
        exp_cont = str(expected["continent"]).lower()
        obs_continents: set[str] = {
            cont
            for c in (probe.countries_all or set())
            if (cont := _derive_continent(c)) is not None
        }
        if probe.continent_code:
            obs_continents.add(probe.continent_code.lower())
        if exp_cont not in obs_continents:
            failures.append(
                f"continent expected {exp_cont}, got {sorted(obs_continents) or 'none'}"
            )

    if "asn" in expected:
        exp_asn = int(expected["asn"])
        obs_asns = probe.asns_all or ({probe.asn} if probe.asn is not None else set())
        if exp_asn not in obs_asns:
            failures.append(f"asn expected {exp_asn}, got {sorted(obs_asns) or 'none'}")

    if "ip_version" in expected:
        exp_ipv = int(expected["ip_version"])
        if probe.ip_version != exp_ipv:
            failures.append(
                f"ip_version expected IPv{exp_ipv}, got IPv{probe.ip_version}"
            )


def _check_geo_soft_fields(
    expected: dict[str, Any], probe: GeoProbeResult, warnings: list[str]
) -> None:
    """Validate granular geo attributes (state, city, zip_code) with WARN on DB drift."""
    if "state" in expected and probe.state:
        country = str(expected.get("country", DEFAULT_COUNTRY))
        variants = _state_variants(country, str(expected["state"]))
        if _normalize_text(probe.state) not in variants:
            warnings.append(
                f"state GeoIP mismatch: expected {expected['state']}, got {probe.state}"
            )

    if "city" in expected:
        exp_city = _normalize_text(str(expected["city"]))
        obs_cities = {_normalize_text(c) for c in probe.cities_all if c}
        if probe.city:
            obs_cities.add(_normalize_text(probe.city))
        if obs_cities and exp_city not in obs_cities:
            warnings.append(
                f"city GeoIP mismatch: expected {expected['city']}, got {sorted(obs_cities)}"
            )

    if "zip_code" in expected:
        exp_zip = _normalize_text(str(expected["zip_code"]))
        obs_zips = {_normalize_text(z) for z in probe.zips_all if z}
        if probe.zip_code:
            obs_zips.add(_normalize_text(probe.zip_code))
        if obs_zips and exp_zip not in obs_zips:
            warnings.append(
                f"zip_code GeoIP mismatch: expected {expected['zip_code']}, got {sorted(obs_zips)}"
            )


def evaluate_geo_match(
    expected: dict[str, Any], probe: GeoProbeResult
) -> tuple[CaseStatus, list[str], list[str]]:
    """Compare expected targeting parameters against GeoProbeResult."""
    failures: list[str] = []
    warnings: list[str] = []
    if not probe.ip or probe.ip_version is None:
        failures.append(f"invalid IP returned: {probe.ip!r}")
        return CaseStatus.FAIL, failures, warnings

    _check_geo_country_continent_asn(expected, probe, failures)
    _check_geo_soft_fields(expected, probe, warnings)

    if failures:
        return CaseStatus.FAIL, failures, warnings
    if warnings:
        return CaseStatus.WARN, failures, warnings
    return CaseStatus.PASS, failures, warnings


def _are_params_compatible(
    selected: set[str],
    candidate: str,
    rules: dict[str, ParamRuleConfig],
    active_tokens: set[str],
) -> bool:
    """Check mutual compatibility between candidate parameter and already selected items."""
    cand_rule = rules.get(candidate)
    if cand_rule and cand_rule.incompatible_with:
        bad = set(cand_rule.incompatible_with)
        if bad & selected or bad & active_tokens:
            return False

    for item in selected:
        item_rule = rules.get(item)
        if (
            item_rule
            and item_rule.incompatible_with
            and candidate in item_rule.incompatible_with
        ):
            return False
    return True


def _check_requires(
    param: str,
    rules: dict[str, ParamRuleConfig],
    available_params: frozenset[str],
    context_tokens: set[str],
) -> tuple[bool, set[str], ProxyServerProtocol | None]:
    """Verify whether a parameter's `requires` constraints can be satisfied."""
    rule = rules.get(param)
    if not rule or not rule.requires:
        return True, set(), None

    needed_params: set[str] = set()
    needed_proto: ProxyServerProtocol | None = None
    for req in rule.requires:
        if req.startswith("protocol:"):
            needed_proto = ProxyServerProtocol(req.split(":", 1)[1])
        elif req in {"sticky", "ip_lock"}:
            context_tokens.add(req)
        elif req in available_params:
            needed_params.add(req)
        else:
            return False, set(), None
    return True, needed_params, needed_proto


def _filter_countries(
    rule: ParamRuleConfig | None, refs: ReferenceTargets
) -> tuple[str, ...]:
    """Select reference countries respecting rule.allowed_countries and allowed_values."""
    candidates = refs.countries
    allowed: set[str] | None = None
    if rule:
        parts = [
            {c.upper() for c in vals}
            for vals in (rule.allowed_countries, rule.allowed_values)
            if vals
        ]
        if parts:
            allowed = set.intersection(*parts)
    if allowed is None:
        return candidates
    filtered = tuple(c for c in candidates if c.upper() in allowed)
    return filtered or (sorted(allowed)[0],)


def _select_country_for_rule(
    rule: ParamRuleConfig | None, default_country: str = DEFAULT_COUNTRY
) -> str:
    """Pick a valid country code respecting rule.allowed_countries."""
    if rule and rule.allowed_countries:
        allowed = [c.upper() for c in rule.allowed_countries]
        return default_country if default_country in allowed else allowed[0]
    return default_country


def _lifetime_allows_ip_lock(rules: dict[str, ParamRuleConfig]) -> bool:
    """Return True if lifetime and iplock_flag rules have no mutual incompatibility."""
    lt_rule = rules.get("lifetime")
    lock_rule = rules.get("iplock_flag")
    if lt_rule and lt_rule.incompatible_with and "ip_lock" in lt_rule.incompatible_with:
        return False
    return not (
        lock_rule
        and lock_rule.incompatible_with
        and "lifetime" in lock_rule.incompatible_with
    )


def _plan_group_1_protocols(provider: RotatingProxyProvider) -> list[LiveTestSpec]:
    """Group 1: rotating requests across all supported protocols."""
    return [
        LiveTestSpec(
            test_id=f"g1_rotating_{proto.value}",
            group=1,
            name=f"Rotating without params ({proto.value.upper()})",
            kind=CheckKind.ROTATING,
            protocol=proto,
        )
        for proto in provider.capabilities.protocols
    ]


def _sticky_unavailable_reason(provider: RotatingProxyProvider) -> str | None:
    """Return skip reason if sticky sessions cannot be built for this provider instance."""
    caps = provider.capabilities
    if not caps.supports_sticky:
        return "Sticky sessions not supported by pool"
    if (
        caps.sticky_strategy
        in {StickyStrategy.NUMERIC_SESSION_ID, StickyStrategy.PORT_RANGE}
        and caps.sticky_range_bounds is None
        and provider.sticky_range is None
    ):
        return (
            "sticky_range is required for this pool's sticky strategy "
            "(pass --sticky-range)"
        )
    return None


def _plan_group_2_sticky(provider: RotatingProxyProvider) -> list[LiveTestSpec]:
    """Group 2: basic sticky session without parameters."""
    skip_reason = _sticky_unavailable_reason(provider)
    if skip_reason:
        return [
            LiveTestSpec(
                test_id="g2_sticky_default",
                group=2,
                name="Sticky without params",
                kind=CheckKind.STICKY,
                skip_reason=skip_reason,
            )
        ]
    return [
        LiveTestSpec(
            test_id="g2_sticky_default",
            group=2,
            name="Sticky without params",
            kind=CheckKind.STICKY,
            sticky=True,
        )
    ]


def _plan_group_3_min_lifetime(
    provider: RotatingProxyProvider, max_wait: float
) -> list[LiveTestSpec]:
    """Group 3: sticky session with minimum lifetime expiration check."""
    caps = provider.capabilities
    sticky_err = _sticky_unavailable_reason(provider)
    if sticky_err or not caps.supports_lifetime:
        return [
            LiveTestSpec(
                test_id="g3_sticky_min_lifetime",
                group=3,
                name="Sticky with min lifetime",
                kind=CheckKind.STICKY_EXPIRE,
                skip_reason=sticky_err or "Sticky lifetime not supported by pool",
            )
        ]

    min_lt = caps.min_lifetime or FALLBACK_MIN_LIFETIME
    wait_s = min_lt.total_seconds()
    if wait_s > max_wait:
        return [
            LiveTestSpec(
                test_id="g3_sticky_min_lifetime",
                group=3,
                name=f"Sticky with min lifetime ({int(wait_s)}s)",
                kind=CheckKind.STICKY_EXPIRE,
                sticky=True,
                lifetime=min_lt,
                skip_reason=f"min_lifetime ({int(wait_s)}s) exceeds --max-wait ({int(max_wait)}s)",
            )
        ]

    return [
        LiveTestSpec(
            test_id="g3_sticky_min_lifetime",
            group=3,
            name=f"Sticky with min lifetime ({int(wait_s)}s)",
            kind=CheckKind.STICKY_EXPIRE,
            sticky=True,
            lifetime=min_lt,
            wait_seconds=wait_s + EXPIRY_GRACE_SECONDS,
        )
    ]


def _plan_group_4_max_lifetime(provider: RotatingProxyProvider) -> list[LiveTestSpec]:
    """Group 4: sticky session with maximum lifetime (stability check only)."""
    caps = provider.capabilities
    sticky_err = _sticky_unavailable_reason(provider)
    if sticky_err or not caps.supports_lifetime:
        return [
            LiveTestSpec(
                test_id="g4_sticky_max_lifetime",
                group=4,
                name="Sticky with max lifetime",
                kind=CheckKind.STICKY,
                skip_reason=sticky_err or "Sticky lifetime not supported by pool",
            )
        ]
    max_lt = caps.max_lifetime or FALLBACK_MAX_LIFETIME
    return [
        LiveTestSpec(
            test_id="g4_sticky_max_lifetime",
            group=4,
            name=f"Sticky with max lifetime ({max_lt})",
            kind=CheckKind.STICKY,
            sticky=True,
            lifetime=max_lt,
        )
    ]


def _plan_group_5_ip_lock(provider: RotatingProxyProvider) -> list[LiveTestSpec]:
    """Group 5: sticky session with ip_lock=True."""
    sticky_err = _sticky_unavailable_reason(provider)
    if sticky_err or not provider.capabilities.supports_ip_lock:
        return [
            LiveTestSpec(
                test_id="g5_sticky_ip_lock",
                group=5,
                name="Sticky with ip_lock=True",
                kind=CheckKind.STICKY,
                skip_reason=sticky_err or "ip_lock not supported by pool",
            )
        ]
    return [
        LiveTestSpec(
            test_id="g5_sticky_ip_lock",
            group=5,
            name="Sticky with ip_lock=True",
            kind=CheckKind.STICKY,
            sticky=True,
            ip_lock=True,
        )
    ]


def _check_ip_lock_1m_support(
    provider: RotatingProxyProvider,
    rules: dict[str, ParamRuleConfig],
    max_wait: float,
) -> str | None:
    """Return skip reason if ip_lock + lifetime='1m' cannot run, else None."""
    caps = provider.capabilities
    reason = _sticky_unavailable_reason(provider)
    if reason is None and (not caps.supports_ip_lock or not caps.supports_lifetime):
        reason = "ip_lock and lifetime must both be supported"
    elif reason is None and not _lifetime_allows_ip_lock(rules):
        reason = "lifetime is incompatible with ip_lock in provider YAML"
    elif (
        reason is None
        and caps.min_lifetime
        and caps.min_lifetime.total_seconds() > ONE_MINUTE_SECONDS
    ):
        reason = f"min_lifetime ({caps.min_lifetime}) > 1m"
    elif (
        reason is None
        and caps.max_lifetime
        and caps.max_lifetime.total_seconds() < ONE_MINUTE_SECONDS
    ):
        reason = f"max_lifetime ({caps.max_lifetime}) < 1m"
    elif reason is None and max_wait < ONE_MINUTE_SECONDS:
        reason = f"1m (60s) exceeds --max-wait ({int(max_wait)}s)"
    return reason


def _plan_group_6_ip_lock_1m(
    provider: RotatingProxyProvider,
    rules: dict[str, ParamRuleConfig],
    max_wait: float,
) -> list[LiveTestSpec]:
    """Group 6: sticky session with ip_lock=True and lifetime='1m'."""
    skip_reason = _check_ip_lock_1m_support(provider, rules, max_wait)
    if skip_reason:
        return [
            LiveTestSpec(
                test_id="g6_sticky_ip_lock_1m",
                group=6,
                name="Sticky with ip_lock + lifetime=1m",
                kind=CheckKind.STICKY_EXPIRE,
                skip_reason=skip_reason,
            )
        ]
    return [
        LiveTestSpec(
            test_id="g6_sticky_ip_lock_1m",
            group=6,
            name="Sticky with ip_lock + lifetime=1m",
            kind=CheckKind.STICKY_EXPIRE,
            sticky=True,
            ip_lock=True,
            lifetime="1m",
            wait_seconds=ONE_MINUTE_SECONDS + EXPIRY_GRACE_SECONDS,
        )
    ]


def _single_param_values(
    param: str, rule: ParamRuleConfig | None, refs: ReferenceTargets
) -> list[tuple[str, Any, dict[str, Any]]]:
    """Return list of (label, arg_value, expected_geo) for a single-parameter sweep."""
    if param == "continent":
        vals = (
            list(rule.allowed_values)
            if rule and rule.allowed_values
            else sorted({c.value for c in Continent})
        )
        return [(v.upper(), v, {"continent": v.lower()}) for v in vals]

    if param == "country":
        return [(c, c, {"country": c}) for c in _filter_countries(rule, refs)]

    if param == "asn":
        return [(str(refs.asn), refs.asn, {"asn": refs.asn})]

    if param == "os":
        vals = (
            list(rule.allowed_values)
            if rule and rule.allowed_values
            else [o.value for o in OSType]
        )
        return [(v, v, {}) for v in vals]

    if param == "ip_version":
        vals = list(rule.allowed_values) if rule and rule.allowed_values else ["4", "6"]
        return [(f"IPv{v}", int(v), {"ip_version": int(v)}) for v in vals]

    return []


def _plan_group_7_single_params(
    provider: RotatingProxyProvider,
    rules: dict[str, ParamRuleConfig],
    refs: ReferenceTargets,
) -> list[LiveTestSpec]:
    """Group 7: sweep all variants for continent, country, asn, os, ip_version."""
    specs: list[LiveTestSpec] = []
    caps = provider.capabilities
    for param in ("continent", "country", "asn", "os", "ip_version"):
        if param not in caps.main_params:
            continue
        rule = rules.get(param)
        ctx: set[str] = set()
        ok, needed_params, needed_proto = _check_requires(
            param, rules, caps.main_params, ctx
        )
        if not ok:
            continue
        is_sticky = "sticky" in ctx and caps.supports_sticky

        for label, val, exp_geo in _single_param_values(param, rule, refs):
            kwargs: dict[str, Any] = {param: val}
            expected = dict(exp_geo)
            if "country" in needed_params:
                country = _select_country_for_rule(rules.get("country"))
                kwargs["country"] = country
                expected["country"] = country
            kind = CheckKind.IP_VERSION if param == "ip_version" else CheckKind.GEO
            specs.append(
                LiveTestSpec(
                    test_id=f"g7_{param}_{label.lower()}",
                    group=7,
                    name=f"Single param {param}={label}",
                    kind=kind,
                    protocol=needed_proto,
                    sticky=is_sticky,
                    proxy_kwargs=kwargs,
                    expected_geo=expected,
                    expected_ip_version=int(val) if param == "ip_version" else None,
                )
            )
    return specs


def _plan_group_8_geo_pairs(
    provider: RotatingProxyProvider,
    rules: dict[str, ParamRuleConfig],
    refs: ReferenceTargets,
) -> list[LiveTestSpec]:
    """Group 8: paired geo targeting (country+state, country+city, country+zip_code)."""
    caps = provider.capabilities
    if "country" not in caps.main_params:
        return []

    pairs: tuple[tuple[str, str], ...] = (
        ("state", refs.state),
        ("city", refs.city),
        ("zip_code", refs.zip_code),
    )
    specs: list[LiveTestSpec] = []
    for sub_param, sub_val in pairs:
        if sub_param not in caps.main_params:
            continue
        sub_rule = rules.get(sub_param)
        country = _select_country_for_rule(sub_rule)
        if not _are_params_compatible({"country"}, sub_param, rules, set()):
            continue
        kwargs = {"country": country, sub_param: sub_val}
        specs.append(
            LiveTestSpec(
                test_id=f"g8_country_{sub_param}",
                group=8,
                name=f"Geo pair country={country} + {sub_param}={sub_val}",
                kind=CheckKind.GEO,
                proxy_kwargs=kwargs,
                expected_geo=dict(kwargs),
            )
        )
    return specs


def _build_maximal_main_params(
    provider: RotatingProxyProvider,
    rules: dict[str, ParamRuleConfig],
    refs: ReferenceTargets,
    active_tokens: set[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Greedily construct the largest compatible set of main_params for Groups 9 & 10."""
    caps = provider.capabilities
    selected: set[str] = set()
    kwargs: dict[str, Any] = {}
    expected: dict[str, Any] = {}

    # Check whether any supported geo field forces US (e.g., state/zip_code allowed_countries=[us]).
    country_override = DEFAULT_COUNTRY
    for geo_key in ("state", "zip_code", "city"):
        if geo_key in caps.main_params:
            country_override = _select_country_for_rule(
                rules.get(geo_key), country_override
            )

    # Order prioritizes country -> granular geo -> continent -> asn -> os -> ip_version.
    priority = (
        "country",
        "city",
        "state",
        "zip_code",
        "continent",
        "asn",
        "os",
        "ip_version",
    )
    for param in priority:
        if param not in caps.main_params:
            continue
        rule = rules.get(param)
        ctx = set(active_tokens)
        ok, needed, needed_proto = _check_requires(param, rules, caps.main_params, ctx)
        if (
            not ok
            or needed_proto is not None
            or ("sticky" not in active_tokens and "sticky" in ctx)
        ):
            continue
        if not needed.issubset(selected):
            continue
        if not _are_params_compatible(selected, param, rules, active_tokens):
            continue

        val, exp = _pick_param_value_for_combined(param, rule, refs, country_override)
        if val is None:
            continue
        selected.add(param)
        kwargs[param] = val
        expected.update(exp)

    return kwargs, expected


def _pick_param_value_for_combined(
    param: str,
    rule: ParamRuleConfig | None,
    refs: ReferenceTargets,
    country_override: str,
) -> tuple[Any, dict[str, Any]]:
    """Choose compatible value + expected dict for combined Groups 9/10."""
    result: tuple[Any, dict[str, Any]] = (None, {})
    if param == "country":
        country = _select_country_for_rule(rule, country_override)
        result = (country, {"country": country})
    elif param == "continent":
        cont = _derive_continent(country_override) or "na"
        if not (rule and rule.allowed_values and cont not in rule.allowed_values):
            result = (cont, {"continent": cont})
    elif param in {"state", "city", "zip_code", "asn"}:
        val = getattr(refs, param)
        result = (val, {param: val})
    elif param == "os":
        val = (
            rule.allowed_values[0]
            if rule and rule.allowed_values
            else OSType.WINDOWS.value
        )
        result = (val, {})
    elif param == "ip_version":
        val = int(rule.allowed_values[0]) if rule and rule.allowed_values else IPV4_NUM
        result = (val, {"ip_version": val})
    return result


def _plan_groups_9_and_10_combined(
    provider: RotatingProxyProvider,
    rules: dict[str, ParamRuleConfig],
    refs: ReferenceTargets,
    max_wait: float,
) -> list[LiveTestSpec]:
    """Groups 9 & 10: all supported main_params rotating, and with ip_lock + lifetime=1m."""
    specs: list[LiveTestSpec] = []
    kwargs_rot, exp_rot = _build_maximal_main_params(provider, rules, refs, set())
    if kwargs_rot:
        specs.append(
            LiveTestSpec(
                test_id="g9_all_main_rotating",
                group=9,
                name=f"All main params rotating ({', '.join(kwargs_rot)})",
                kind=CheckKind.GEO,
                proxy_kwargs=kwargs_rot,
                expected_geo=exp_rot,
                expected_ip_version=kwargs_rot.get("ip_version"),
                verify_rotation=True,
            )
        )

    skip_reason = _check_ip_lock_1m_support(provider, rules, max_wait)
    if skip_reason:
        specs.append(
            LiveTestSpec(
                test_id="g10_all_main_ip_lock_1m",
                group=10,
                name="All main params + ip_lock + lifetime=1m",
                kind=CheckKind.STICKY_EXPIRE,
                skip_reason=skip_reason,
            )
        )
    else:
        kwargs_10, exp_10 = _build_maximal_main_params(
            provider, rules, refs, {"sticky", "ip_lock", "lifetime"}
        )
        specs.append(
            LiveTestSpec(
                test_id="g10_all_main_ip_lock_1m",
                group=10,
                name=f"All main params + ip_lock + 1m ({', '.join(kwargs_10)})",
                kind=CheckKind.STICKY_EXPIRE,
                sticky=True,
                ip_lock=True,
                lifetime="1m",
                proxy_kwargs=kwargs_10,
                expected_geo=exp_10,
                expected_ip_version=kwargs_10.get("ip_version"),
                wait_seconds=ONE_MINUTE_SECONDS + EXPIRY_GRACE_SECONDS,
            )
        )
    return specs


def build_test_plan(
    provider: RotatingProxyProvider,
    resolved_pool: ResolvedPoolConfig,
    refs: ReferenceTargets,
    max_wait: float,
) -> list[LiveTestSpec]:
    """Build the complete list of LiveTestSpec cases across groups 1-10."""
    rules = resolved_pool.auth_format.main_params
    specs: list[LiveTestSpec] = []
    specs.extend(_plan_group_1_protocols(provider))
    specs.extend(_plan_group_2_sticky(provider))
    specs.extend(_plan_group_3_min_lifetime(provider, max_wait))
    specs.extend(_plan_group_4_max_lifetime(provider))
    specs.extend(_plan_group_5_ip_lock(provider))
    specs.extend(_plan_group_6_ip_lock_1m(provider, rules, max_wait))
    specs.extend(_plan_group_7_single_params(provider, rules, refs))
    specs.extend(_plan_group_8_geo_pairs(provider, rules, refs))
    specs.extend(_plan_groups_9_and_10_combined(provider, rules, refs, max_wait))
    return specs


def select_target_url(
    provider_name: str, expected_ip_version: int | None
) -> tuple[str, str]:
    """Select target endpoint URL and parser kind based on provider and IP version."""
    is_oxy = provider_name.strip().lower() == ProxyProviderName.OXYLABS.value
    if expected_ip_version == IPV4_NUM:
        return (OXYLABS_IP_URL, "plain") if is_oxy else (IPV4_URL, "plain")
    if expected_ip_version == IPV6_NUM:
        return (OXYLABS_IP_URL, "plain") if is_oxy else (IPV6_URL, "plain")
    return (OXYLABS_GEO_URL, "oxylabs") if is_oxy else (IPGEO_URL, "ipgeo")


def _parse_probe_response(
    response: httpx2.Response, parser_kind: str
) -> GeoProbeResult:
    """Parse HTTP response into GeoProbeResult using selected parser kind."""
    encoding = response.headers.get("content-encoding")
    if parser_kind == "plain":
        return parse_plain_ip(response.text, response.http_version, encoding)
    payload = response.json()
    if parser_kind == "oxylabs":
        return parse_oxylabs_location(payload, response.http_version, encoding)
    return parse_ipgeo_myip_link(payload, response.http_version, encoding)


def _estimate_http_fallback_bytes(response: httpx2.Response) -> tuple[int, int]:
    """Estimate HTTP request/response bytes if wire-level counting is unavailable."""
    req = response.request
    req_headers_bytes = sum(len(k) + len(v) + 4 for k, v in req.headers.raw)
    tx = len(req.method) + len(str(req.url)) + 12 + req_headers_bytes + len(req.content)
    resp_headers_bytes = sum(len(k) + len(v) + 4 for k, v in response.headers.raw)
    rx = resp_headers_bytes + response.num_bytes_downloaded
    return tx, rx


@dataclass(frozen=True)
class ProbeContext:
    """Shared execution context for running probes under concurrency control."""

    provider: RotatingProxyProvider
    settings: RunSettings
    semaphore: asyncio.Semaphore
    metrics: TrafficMetrics


async def probe_once(
    proxy: GeneratedProxy,
    expected_ip_version: int | None,
    ctx: ProbeContext,
) -> GeoProbeResult:
    """Execute one proxied HTTP request with retries and traffic metering."""
    hx2, _ = _require_http_libs()
    url, parser_kind = select_target_url(
        str(ctx.provider.provider_name), expected_ip_version
    )
    last_exc: Exception | None = None

    async with ctx.semaphore:
        for attempt in range(ctx.settings.retries + 1):
            try:
                async with build_counting_client(
                    proxy.url, ctx.settings.timeout, ctx.metrics
                ) as client:
                    response = await client.get(url)
                    fb_tx, fb_rx = _estimate_http_fallback_bytes(response)
                    ctx.metrics.record_response(
                        response, fallback_tx=fb_tx, fallback_rx=fb_rx
                    )
                    if (
                        response.status_code in HTTP_RETRY_STATUSES
                        and attempt < ctx.settings.retries
                    ):
                        await asyncio.sleep(float(attempt + 1))
                        continue
                    if not (HTTP_OK_MIN <= response.status_code < HTTP_OK_MAX):
                        raise RuntimeError(f"HTTP {response.status_code} from {url}")
                    return _parse_probe_response(response, parser_kind)
            except (
                hx2.TimeoutException,
                hx2.ProxyError,
                hx2.ConnectError,
                hx2.TransportError,
                ValueError,
            ) as exc:
                last_exc = exc
                if attempt < ctx.settings.retries:
                    await asyncio.sleep(float(attempt + 1))

    raise RuntimeError(
        f"Request failed after {ctx.settings.retries + 1} attempts: {last_exc}"
    )


def _build_proxy_for_spec(
    provider: RotatingProxyProvider, spec: LiveTestSpec
) -> GeneratedProxy:
    """Call provider.get_sticky or provider.get_proxy according to LiveTestSpec."""
    if spec.sticky:
        return provider.get_sticky(
            protocol=spec.protocol,
            ip_lock=spec.ip_lock,
            lifetime=spec.lifetime,
            **spec.proxy_kwargs,
        )
    return provider.get_proxy(
        protocol=spec.protocol,
        sticky=False,
        **spec.proxy_kwargs,
    )


async def _run_probe_series(
    proxy: GeneratedProxy | None,
    spec: LiveTestSpec,
    count: int,
    ctx: ProbeContext,
) -> list[GeoProbeResult]:
    """Run `count` sequential requests (reusing proxy when sticky, or regenerating when rotating)."""
    results: list[GeoProbeResult] = []
    for _ in range(count):
        target_proxy = proxy or _build_proxy_for_spec(ctx.provider, spec)
        res = await probe_once(target_proxy, spec.expected_ip_version, ctx)
        results.append(res)
    return results


def _collect_meta(
    probes: Sequence[GeoProbeResult],
) -> tuple[list[str], list[str], list[str]]:
    """Extract unique-preserving IPs, HTTP versions, and encodings."""
    ips = [p.ip for p in probes if p.ip]
    http_vers = list(dict.fromkeys(p.http_version for p in probes))
    encs = list(dict.fromkeys(p.encoding or "none" for p in probes))
    return ips, http_vers, encs


async def _execute_rotating_or_geo(
    spec: LiveTestSpec,
    ctx: ProbeContext,
) -> CaseOutcome:
    """Execute rotating, geo, or ip_version test case."""
    count = (
        DEFAULT_ROTATION_SERIES
        if spec.kind == CheckKind.ROTATING or spec.verify_rotation
        else 1
    )
    probes = await _run_probe_series(None, spec, count, ctx)
    ips, http_vers, encs = _collect_meta(probes)

    warnings: list[str] = []
    failures: list[str] = []
    if (spec.kind == CheckKind.ROTATING or spec.verify_rotation) and len(
        set(ips)
    ) < MIN_ROTATION_UNIQUE_IPS:
        failures.append(f"IP did not rotate across {count} requests: {ips}")

    if spec.expected_geo or spec.expected_ip_version:
        geo_status, geo_fails, geo_warns = evaluate_geo_match(
            spec.expected_geo, probes[0]
        )
        failures.extend(geo_fails)
        warnings.extend(geo_warns)
        if geo_status == CaseStatus.WARN and not failures:
            return CaseOutcome(
                spec=spec,
                status=CaseStatus.WARN,
                summary=f"GeoIP warning ({', '.join(warnings)})",
                ips=ips,
                warnings=warnings,
                http_versions=http_vers,
                encodings=encs,
            )

    if failures:
        return CaseOutcome(
            spec=spec,
            status=CaseStatus.FAIL,
            summary="; ".join(failures),
            ips=ips,
            warnings=warnings,
            http_versions=http_vers,
            encodings=encs,
        )

    return CaseOutcome(
        spec=spec,
        status=CaseStatus.PASS,
        summary=f"OK (IPs: {', '.join(ips)})",
        ips=ips,
        http_versions=http_vers,
        encodings=encs,
    )


async def _execute_sticky(spec: LiveTestSpec, ctx: ProbeContext) -> CaseOutcome:
    """Execute sticky stability test case."""
    proxy = _build_proxy_for_spec(ctx.provider, spec)
    probes = await _run_probe_series(proxy, spec, DEFAULT_STICKY_SERIES, ctx)
    ips, http_vers, encs = _collect_meta(probes)
    if len(set(ips)) != 1:
        return CaseOutcome(
            spec=spec,
            status=CaseStatus.FAIL,
            summary=f"Sticky IP changed unexpectedly: {ips}",
            ips=ips,
            http_versions=http_vers,
            encodings=encs,
        )
    return CaseOutcome(
        spec=spec,
        status=CaseStatus.PASS,
        summary=f"Sticky IP held ({ips[0]}) across {DEFAULT_STICKY_SERIES} requests",
        ips=ips,
        http_versions=http_vers,
        encodings=encs,
    )


async def _execute_sticky_expire(spec: LiveTestSpec, ctx: ProbeContext) -> CaseOutcome:
    """Execute sticky lifetime expiration test (before wait -> same IP, after wait -> new IP)."""
    proxy = _build_proxy_for_spec(ctx.provider, spec)
    t0 = time.monotonic()
    before_probes = await _run_probe_series(proxy, spec, 2, ctx)
    before_ips = [p.ip for p in before_probes]
    if len(set(before_ips)) != 1:
        ips, http_vers, encs = _collect_meta(before_probes)
        return CaseOutcome(
            spec=spec,
            status=CaseStatus.FAIL,
            summary=f"Sticky IP rotated before expiration: {before_ips}",
            ips=ips,
            http_versions=http_vers,
            encodings=encs,
        )

    geo_warnings: list[str] = []
    if spec.expected_geo:
        geo_status, geo_fails, geo_warns = evaluate_geo_match(
            spec.expected_geo, before_probes[0]
        )
        geo_warnings.extend(geo_warns)
        if geo_status == CaseStatus.FAIL:
            ips, http_vers, encs = _collect_meta(before_probes)
            return CaseOutcome(
                spec=spec,
                status=CaseStatus.FAIL,
                summary="; ".join(geo_fails),
                ips=ips,
                warnings=geo_warnings,
                http_versions=http_vers,
                encodings=encs,
            )

    elapsed = time.monotonic() - t0
    remaining = max(0.0, (spec.wait_seconds or 0.0) - elapsed)
    if remaining > 0:
        await asyncio.sleep(remaining)

    after_probe = await probe_once(proxy, spec.expected_ip_version, ctx)
    all_probes = [*before_probes, after_probe]
    ips, http_vers, encs = _collect_meta(all_probes)
    if after_probe.ip == before_ips[0]:
        return CaseOutcome(
            spec=spec,
            status=CaseStatus.FAIL,
            summary=f"IP did not rotate after waiting {spec.wait_seconds:.1f}s ({after_probe.ip})",
            ips=ips,
            warnings=geo_warnings,
            http_versions=http_vers,
            encodings=encs,
        )

    status = CaseStatus.WARN if geo_warnings else CaseStatus.PASS
    return CaseOutcome(
        spec=spec,
        status=status,
        summary=f"Held {before_ips[0]}, rotated to {after_probe.ip} after {spec.wait_seconds:.0f}s",
        ips=ips,
        warnings=geo_warnings,
        http_versions=http_vers,
        encodings=encs,
    )


async def execute_test_spec(
    provider: RotatingProxyProvider,
    spec: LiveTestSpec,
    settings: RunSettings,
    semaphore: asyncio.Semaphore,
    total_metrics: TrafficMetrics,
) -> CaseOutcome:
    """Execute a single LiveTestSpec and merge per-case traffic metrics into total_metrics."""
    if spec.skip_reason:
        return CaseOutcome(spec=spec, status=CaseStatus.SKIP, summary=spec.skip_reason)

    start = time.monotonic()
    case_metrics = TrafficMetrics(mode=total_metrics.mode)
    ctx = ProbeContext(
        provider=provider,
        settings=settings,
        semaphore=semaphore,
        metrics=case_metrics,
    )
    try:
        if spec.kind == CheckKind.STICKY:
            outcome = await _execute_sticky(spec, ctx)
        elif spec.kind == CheckKind.STICKY_EXPIRE:
            outcome = await _execute_sticky_expire(spec, ctx)
        else:
            outcome = await _execute_rotating_or_geo(spec, ctx)
    except Exception as exc:
        outcome = CaseOutcome(
            spec=spec,
            status=CaseStatus.FAIL,
            summary=f"Error: {sanitize_error_text(str(exc), provider)}",
        )

    outcome.duration_s = time.monotonic() - start
    outcome.tx_bytes = case_metrics.tx_bytes
    outcome.rx_bytes = case_metrics.rx_bytes

    total_metrics.tx_bytes += case_metrics.tx_bytes
    total_metrics.rx_bytes += case_metrics.rx_bytes
    total_metrics.requests += case_metrics.requests
    total_metrics.http2_requests += case_metrics.http2_requests
    total_metrics.compressed_requests += case_metrics.compressed_requests
    if case_metrics.mode == "http":
        total_metrics.mode = "http"
    return outcome


class ProgressDisplay:
    """Live progress indicator for TTY (in-place bar) and non-TTY (per-test lines)."""

    def __init__(
        self, total: int, traffic: TrafficMetrics, *, enabled: bool = True
    ) -> None:
        self.total = total
        self.traffic = traffic
        self.enabled = enabled
        self.done = 0
        self.counts: dict[CaseStatus, int] = {s: 0 for s in CaseStatus}
        self.active_names: set[str] = set()
        self._start = time.monotonic()
        self._tick = 0
        self._is_tty = bool(getattr(sys.stdout, "isatty", lambda: False)())
        encoding = (getattr(sys.stdout, "encoding", None) or "").lower()
        self._fill_char, self._empty_char = (
            ("█", "░") if "utf" in encoding else ("#", "-")
        )

    def on_start(self, name: str) -> None:
        """Register a running test name."""
        self.active_names.add(name)

    def on_finish(self, outcome: CaseOutcome) -> None:
        """Update counters when a test finishes and emit non-TTY line if applicable."""
        self.done += 1
        self.counts[outcome.status] += 1
        self.active_names.discard(outcome.spec.name)
        if not self.enabled:
            return
        if self._is_tty:
            self.render_tty()
        else:
            print(
                f"  [{self.done:>{len(str(self.total))}}/{self.total}] "
                f"[{outcome.status.value:4s}] {outcome.spec.name} ({outcome.duration_s:.1f}s)",
                flush=True,
            )

    def format_bar(self) -> str:
        """Format single-line progress bar with counters, elapsed time, and traffic."""
        ratio = (self.done / self.total) if self.total > 0 else 1.0
        filled = int(PROGRESS_BAR_WIDTH * ratio)
        bar = f"{self._fill_char * filled}{self._empty_char * (PROGRESS_BAR_WIDTH - filled)}"
        spinner = SPINNER_FRAMES[self._tick % len(SPINNER_FRAMES)]
        elapsed = time.monotonic() - self._start
        pct = int(ratio * 100)
        active_label = next(iter(sorted(self.active_names)), "finishing")
        if len(active_label) > MAX_ACTIVE_LABEL_LEN:
            active_label = f"{active_label[: MAX_ACTIVE_LABEL_LEN - 3]}..."
        return (
            f"{spinner} [{bar}] {self.done}/{self.total} ({pct:3d}%) | "
            f"{elapsed:5.1f}s | "
            f"P:{self.counts[CaseStatus.PASS]} W:{self.counts[CaseStatus.WARN]} "
            f"F:{self.counts[CaseStatus.FAIL]} S:{self.counts[CaseStatus.SKIP]} | "
            f"{format_bytes(self.traffic.total_bytes)} | {active_label}"
        )

    def render_tty(self) -> None:
        """Redraw progress bar in-place on TTY."""
        if not (self.enabled and self._is_tty):
            return
        self._tick += 1
        sys.stdout.write(f"\r{self.format_bar()}\x1b[K")
        sys.stdout.flush()

    def clear(self) -> None:
        """Clear TTY progress line before printing final report."""
        if self.enabled and self._is_tty:
            sys.stdout.write("\r\x1b[K")
            sys.stdout.flush()


async def _progress_ticker(progress: ProgressDisplay) -> None:
    """Periodically refresh TTY spinner and elapsed timer while tests execute."""
    while True:
        progress.render_tty()
        await asyncio.sleep(PROGRESS_TICK_SECONDS)


async def run_test_suite(
    provider: RotatingProxyProvider,
    specs: Sequence[LiveTestSpec],
    settings: RunSettings,
) -> LiveTestReport:
    """Run all planned test cases concurrently using asyncio.TaskGroup."""
    started_dt = datetime.now(UTC)
    t_start = time.monotonic()
    semaphore = asyncio.Semaphore(max(1, settings.concurrency))
    total_metrics = TrafficMetrics()
    outcomes: list[CaseOutcome | None] = [None] * len(specs)
    progress = ProgressDisplay(
        len(specs), total_metrics, enabled=settings.show_progress
    )

    async def _worker(idx: int, spec: LiveTestSpec) -> None:
        if not spec.skip_reason:
            progress.on_start(spec.name)
        outcome = await execute_test_spec(
            provider, spec, settings, semaphore, total_metrics
        )
        outcomes[idx] = outcome
        progress.on_finish(outcome)

    ticker = asyncio.create_task(_progress_ticker(progress))
    try:
        async with asyncio.TaskGroup() as tg:
            for idx, spec in enumerate(specs):
                tg.create_task(_worker(idx, spec))
    finally:
        ticker.cancel()
        await asyncio.gather(ticker, return_exceptions=True)
        progress.clear()

    finished_dt = datetime.now(UTC)
    resolved_outcomes = [o for o in outcomes if o is not None]
    return LiveTestReport(
        provider=str(provider.provider_name),
        pool=provider.proxy_pool.value,
        started_at=started_dt.isoformat(),
        finished_at=finished_dt.isoformat(),
        duration_s=time.monotonic() - t_start,
        traffic=total_metrics,
        outcomes=resolved_outcomes,
    )


def render_console_report(report: LiveTestReport) -> str:
    """Render concise human-readable summary for stdout."""
    counts = report.count_by_status()
    lines = [
        f"\n=== Live Proxy Pool Report: {report.provider} [{report.pool}] ===",
        f"Duration: {report.duration_s:.2f}s | Tests: {len(report.outcomes)} | "
        f"PASS: {counts[CaseStatus.PASS]}, WARN: {counts[CaseStatus.WARN]}, "
        f"FAIL: {counts[CaseStatus.FAIL]}, SKIP: {counts[CaseStatus.SKIP]}",
        f"Traffic ({report.traffic.mode}): TX {format_bytes(report.traffic.tx_bytes)} | "
        f"RX {format_bytes(report.traffic.rx_bytes)} | "
        f"Total {format_bytes(report.traffic.total_bytes)}",
        f"Requests: {report.traffic.requests} | HTTP/2: {report.traffic.http2_requests} | "
        f"Compressed: {report.traffic.compressed_requests}\n",
    ]
    for outcome in report.outcomes:
        tag = f"[{outcome.status.value:4s}]"
        lines.append(
            f"{tag} G{outcome.spec.group:<2d} {outcome.spec.name:<48s} | "
            f"{outcome.duration_s:5.1f}s | {outcome.summary}"
        )
    return "\n".join(lines)


def render_markdown_report(report: LiveTestReport) -> str:
    """Render full Markdown report suitable for documentation or sharing."""
    counts = report.count_by_status()
    t = report.traffic
    lines = [
        f"# Live Proxy Pool Test Report: `{report.provider}` (`{report.pool}`)",
        "",
        f"- **Started:** `{report.started_at}`",
        f"- **Finished:** `{report.finished_at}`",
        f"- **Duration:** `{report.duration_s:.2f}s`",
        f"- **Summary:** PASS={counts[CaseStatus.PASS]}, WARN={counts[CaseStatus.WARN]}, "
        f"FAIL={counts[CaseStatus.FAIL]}, SKIP={counts[CaseStatus.SKIP]}",
        f"- **Traffic ({t.mode}):** TX `{format_bytes(t.tx_bytes)}`, "
        f"RX `{format_bytes(t.rx_bytes)}`, Total `{format_bytes(t.total_bytes)}`",
        f"- **Protocol / Encoding:** Requests={t.requests}, HTTP/2={t.http2_requests}, "
        f"Compressed={t.compressed_requests}",
        "",
        "| Group | Test | Status | Duration | Traffic (TX/RX) | HTTP / Enc | Result |",
        "| :---: | :--- | :---: | :---: | :--- | :--- | :--- |",
    ]
    for o in report.outcomes:
        traffic_cell = f"{o.tx_bytes}B / {o.rx_bytes}B"
        proto_cell = (
            f"{','.join(o.http_versions) or '-'} / {','.join(o.encodings) or '-'}"
        )
        summary_escaped = o.summary.replace("|", "\\|")
        lines.append(
            f"| {o.spec.group} | {o.spec.name} | **{o.status.value}** | "
            f"{o.duration_s:.1f}s | {traffic_cell} | {proto_cell} | {summary_escaped} |"
        )
    return "\n".join(lines) + "\n"


def render_json_report(report: LiveTestReport) -> str:
    """Render structured JSON report."""
    payload = {
        "provider": report.provider,
        "pool": report.pool,
        "started_at": report.started_at,
        "finished_at": report.finished_at,
        "duration_s": round(report.duration_s, 3),
        "summary": {s.value: c for s, c in report.count_by_status().items()},
        "traffic": {
            "mode": report.traffic.mode,
            "tx_bytes": report.traffic.tx_bytes,
            "rx_bytes": report.traffic.rx_bytes,
            "total_bytes": report.traffic.total_bytes,
            "requests": report.traffic.requests,
            "http2_requests": report.traffic.http2_requests,
            "compressed_requests": report.traffic.compressed_requests,
        },
        "tests": [
            {
                "id": o.spec.test_id,
                "group": o.spec.group,
                "name": o.spec.name,
                "status": o.status.value,
                "duration_s": round(o.duration_s, 3),
                "summary": o.summary,
                "ips": o.ips,
                "warnings": o.warnings,
                "tx_bytes": o.tx_bytes,
                "rx_bytes": o.rx_bytes,
                "http_versions": o.http_versions,
                "encodings": o.encodings,
            }
            for o in report.outcomes
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def save_report(report: LiveTestReport, output_path: Path, report_format: str) -> Path:
    """Save report to disk in Markdown or JSON format."""
    fmt = report_format
    if fmt == "auto":
        fmt = "json" if output_path.suffix.lower() == ".json" else "md"
    content = (
        render_json_report(report) if fmt == "json" else render_markdown_report(report)
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return output_path


def _parse_sticky_range(raw: str | None) -> int | tuple[int, int] | None:
    """Parse --sticky-range CLI option ('N' or 'min:max' / 'min-max')."""
    if not raw:
        return None
    cleaned = raw.strip()
    if ":" in cleaned or "-" in cleaned:
        sep = ":" if ":" in cleaned else "-"
        lo, hi = cleaned.split(sep, 1)
        return (int(lo.strip()), int(hi.strip()))
    return int(cleaned)


def _parse_extra_params(items: Sequence[str] | None) -> dict[str, str] | None:
    """Parse repeated --extra-param key=value arguments."""
    if not items:
        return None
    result: dict[str, str] = {}
    for item in items:
        parts = item.split("=", 1)
        if len(parts) != MAX_KEY_VALUE_SPLIT or not parts[0].strip():
            raise ValueError(
                f"Invalid --extra-param format: {item!r}, expected key=value"
            )
        result[parts[0].strip()] = parts[1].strip()
    return result


def resolve_credentials(
    provider: str,
    pool: str,
    username: str | None,
    password: str | None,
) -> tuple[str | None, str | None]:
    """Resolve optional username and password from CLI args or environment variables."""
    prov_key = provider.strip().upper().replace("-", "_")
    pool_key = pool.strip().upper()
    resolved_user = (
        username
        or os.environ.get("PROSTOR_USERNAME")
        or os.environ.get(f"PROV_{prov_key}_{pool_key}_USER")
        or os.environ.get(f"PROV_{prov_key}_USER")
    )
    resolved_pass = (
        password
        or os.environ.get("PROSTOR_PASSWORD")
        or os.environ.get(f"PROV_{prov_key}_{pool_key}_PASSWORD")
        or os.environ.get(f"PROV_{prov_key}_PASSWORD")
    )
    return resolved_user, resolved_pass


def build_arg_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Run live async E2E verification against a prostor proxy provider pool."
    )
    parser.add_argument(
        "provider", help="Provider name (e.g. oxylabs, soax, floppydata)"
    )
    parser.add_argument(
        "pool",
        choices=[p.value for p in ProxyPoolType],
        help="Proxy pool type",
    )
    parser.add_argument(
        "-u", "--username", default=None, help="Proxy username (optional)"
    )
    parser.add_argument(
        "-p", "--password", default=None, help="Proxy password (optional)"
    )
    parser.add_argument(
        "-o", "--output", type=Path, default=None, help="Output report file path"
    )
    parser.add_argument(
        "--format",
        choices=["auto", "md", "json"],
        default="auto",
        help="Output file format (default: auto by extension)",
    )
    parser.add_argument(
        "--config", type=Path, default=None, help="Custom provider YAML path"
    )
    parser.add_argument("--host", default=None, help="Gateway host override")
    parser.add_argument("--port", type=int, default=None, help="Gateway port override")
    parser.add_argument(
        "--sticky-range", default=None, help="Sticky range ('N' or 'min:max')"
    )
    parser.add_argument(
        "--extra-param", action="append", default=None, help="Extra param key=val"
    )
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    parser.add_argument("--retries", type=int, default=DEFAULT_RETRIES)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--max-wait", type=float, default=DEFAULT_MAX_WAIT)
    parser.add_argument("--country", nargs="+", default=list(DEFAULT_COUNTRIES))
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--city", default=DEFAULT_CITY)
    parser.add_argument("--zip-code", default=DEFAULT_ZIP_CODE)
    parser.add_argument("--asn", type=int, default=DEFAULT_ASN)
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="Disable live progress output during test execution",
    )
    return parser


def _init_provider_and_pool(
    args: argparse.Namespace,
) -> tuple[RotatingProxyProvider, ResolvedPoolConfig]:
    """Initialize RotatingProxyProvider and resolve its YAML pool configuration."""
    username, password = resolve_credentials(
        args.provider, args.pool, args.username, args.password
    )
    sticky_range = _parse_sticky_range(args.sticky_range)
    extra_params = _parse_extra_params(args.extra_param)

    if args.config is not None:
        provider = RotatingProxyProvider.from_config(
            args.config,
            args.pool,
            username=username,
            password=password,
            extra_params=extra_params,
            host_override=args.host,
            port_override=args.port,
            sticky_range=sticky_range,
        )
        provider_cfg = load_custom_provider_config(args.config)
    else:
        provider = RotatingProxyProvider(
            args.provider,
            args.pool,
            username=username,
            password=password,
            extra_params=extra_params,
            host_override=args.host,
            port_override=args.port,
            sticky_range=sticky_range,
        )
        provider_cfg = load_provider_config(
            ProxyProviderName(args.provider.strip().lower())
        )

    resolved_pool = resolve_pool_config(provider_cfg, ProxyPoolType(args.pool))
    return provider, resolved_pool


async def async_main(argv: Sequence[str] | None = None) -> int:
    """Async entrypoint executing the CLI workflow."""
    args = build_arg_parser().parse_args(argv)
    try:
        _require_http_libs()
        provider, resolved_pool = _init_provider_and_pool(args)
    except (ProxyBuilderError, ValueError, RuntimeError) as exc:
        print(f"[ERROR] Initialization failed: {exc}", file=sys.stderr)
        return 2

    refs = ReferenceTargets(
        countries=tuple(c.upper() for c in args.country),
        state=args.state,
        city=args.city,
        zip_code=args.zip_code,
        asn=args.asn,
    )
    settings = RunSettings(
        concurrency=args.concurrency,
        retries=args.retries,
        timeout=args.timeout,
        max_wait=args.max_wait,
        output_path=args.output,
        report_format=args.format,
        show_progress=not args.no_progress,
    )

    specs = build_test_plan(provider, resolved_pool, refs, settings.max_wait)
    print(
        f"Starting {len(specs)} live checks for {provider.provider_name} "
        f"[{provider.proxy_pool.value}] (user={mask_secret(provider.username) or 'none'})..."
    )
    report = await run_test_suite(provider, specs, settings)
    print(render_console_report(report))

    if settings.output_path is not None:
        saved = save_report(report, settings.output_path, settings.report_format)
        print(f"\nReport saved to: {saved}")

    counts = report.count_by_status()
    return 1 if counts[CaseStatus.FAIL] > 0 else 0


def main(argv: Sequence[str] | None = None) -> int:
    """Synchronous CLI wrapper."""
    return asyncio.run(async_main(argv))


if __name__ == "__main__":
    raise SystemExit(main())
