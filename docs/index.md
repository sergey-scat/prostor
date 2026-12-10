<p align="center">
  <img src="assets/logo_light.png#only-light" alt="prostor logo" width="256">
  <img src="assets/logo_dark.png#only-dark" alt="prostor logo" width="256">
</p>


> **PROSTOR** (`PRO`xy `ST`ring `OR`chestrator) — *Universal rotating proxy adapter and connection engine for Python.*

[![Python Version](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![Type Checked: ty](https://img.shields.io/badge/type%20checked-ty-blueviolet.svg)](https://github.com/astral-sh/ty)
[![Tests](https://img.shields.io/badge/tests-1127%20passed-success.svg)](https://github.com/sergey-scat/prostor)
[![Coverage](https://img.shields.io/badge/coverage-100%25-brightgreen.svg)](https://github.com/sergey-scat/prostor)

A clean, declarative, high-performance Python library for generating rotating and sticky proxy connection strings and data objects. Seamlessly switch between proxy providers with **zero changes** to your scraping and automation logic.

---

## The Problem

Different rotating proxy providers (Byteful, Oxylabs, IPRoyal, DataImpulse, SOAX, WebShare, Decodo, PacketStream, etc.) implement wildly incompatible credential formats:

- **Auth Target**: Some attach parameters to the username (`user-country-us`), others to the password (`pass_country-us`).
- **Separators & Delimiters**: Providers use `-`, `_`, `;`, `.`, or combinations like `__` and `;`.
- **Formatting Styles**: Key-value pairs (`country-us`, `cr.us`, `cc-US`), positional tokens (`user-us-rotate`), or custom prefixes (`customer-`, `user-`, `network-mob-`).
- **Session Durations**: Different units and formats—minutes, seconds, duration flags (`rotate-timed_3600`, `sesstime-10`, `sessttl.60`, `2h`).
- **Sticky Session Strategies**: Random session IDs (8 characters across built-in providers, configurable for custom providers) vs. dynamic gateway port ranges (e.g. `8001–63000` or `10001–63000`).
- **Geographic Formatting**: Lowercase vs uppercase ISO codes (`us` vs `US`), short region codes vs full state names (`ny` vs `us_new_york`), compact city strings (`newyork` vs `new_york`).

Switching proxy providers usually forces developers to rewrite networking code, reformat connection strings, and debug subtle authentication bugs.

---

## The Solution

`prostor` provides a **single, unified facade** (`RotatingProxyProvider`) and a **declarative YAML-driven engine**. You define what you need (e.g., *a sticky residential proxy in New York for 120 minutes*), and the library builds the exact URL string and connection details required by the selected provider.

Switching providers requires changing only the `provider_name` and account credentials in your configuration.

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

# 1. Initialize provider facade
provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.IPROYAL,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_username",
    password="my_password",
)

# 2. Request a sticky proxy with targeting
proxy = provider.get_sticky(
    lifetime="2h",
    country="US",
    state="NY",
    city="New York",
)

print(proxy.url)
# http://my_username:my_password_country-us_state-newyork_city-newyorkcity_session-A1b2C3d4_lifetime-2h@geo.iproyal.com:12321
```

---

## Architecture

`prostor` consists of two distinct components designed for different proxy workflows:

```mermaid
flowchart TD
    subgraph Dynamic["Dynamic Rotating Gateway"]
        Req["User Request (get_proxy / get_sticky)"] --> Val["Validation & Normalization (validators.py)"]
        Val --> Cfg["YAML Config Resolver & Cache (config.py)"]
        Cfg --> Bld["Declarative Assembly Engine (builder.py)"]
        Bld --> PS1["GeneratedProxy Object (proxy_string.ProxyServer)"]
    end

    subgraph Static["Static Proxy Pool"]
        List["Proxy List / File (proxies.txt)"] --> Pool["StaticProxyPool (pool.py)"]
        Pool --> Sync["Thread Synchronization (RLock)"]
        Sync --> Strat["Strategy: Round-Robin / Random"]
        Strat --> PS2["ProxyServer Object (proxy_string)"]
    end

    PS1 --> Out["Integration: requests, httpx, playwright, selenium"]
    PS2 --> Out
```

1. **Dynamic Gateway Rotation (`RotatingProxyProvider`)**: Connects to rotating provider gateways, dynamically constructing session IDs, lifetime parameters, and geo-targeting credentials.
2. **Static Pool Management (`StaticProxyPool`)**: Manages in-memory rotation, quarantine of dead IPs, and consumption tracking for downloaded static proxy lists.

---

## Key Features

- **Unified API**: One method (`get_proxy()`) across all providers.
- **12 Built-in Benchmark Providers**: Byteful, DataImpulse, Decodo, Evomi, FloppyData, IPRoyal, NodeMaven, OxyLabs, PacketStream, Proxy-Seller, SOAX, and WebShare.
- **Multiple Proxy Pools**: Residential, Mobile, Datacenter, and ISP pools.
- **Rich Geographic & Network Targeting**: Country, state/province, city, postal/ZIP code, ASN, and OS fingerprint targeting, plus provider-specific `extra_params` (e.g., Evomi `http3`/`adblock`, SOAX `network`/`onerror`, Byteful `smartpath`, IPRoyal `streaming`/`region`).
- **ISO 3166 Validation & Normalization**: Built-in integration with `pycountry` to normalize countries, codes, and subdivisions automatically.
- **Flexible Session Lifetimes**: Integer minutes, human-friendly duration strings (`"30s"`, `"10m"`, `"2h"`, `"1d"`), or `datetime.timedelta`.
- **Dual Sticky Session Support**: Transparent handling of both session ID generation (cryptographically secure) and dynamic gateway port-range allocation.
- **Strict Sticky IP Lock (`ip_lock=True`)**: Enforce hard sticky sessions that prevent proxy providers from silently switching exit nodes when an IP disconnects. Supported via alternative session keys (Decodo, OxyLabs, Evomi) or suffix flags (SOAX, NodeMaven, IPRoyal, FloppyData).
- **Fail-Fast by Default & Graceful Fallback**: Strict validation (`strict=True`) prevents silent targeting misconfigurations in production by raising `UnsupportedParameterError`. Lenient mode (`strict=False`) emits `UnsupportedParameterWarning` and safely omits unsupported targeting features.
- **Log-Safe Credentials & Client Adapters**: Built-in [`ProxyServer`](https://github.com/sergey-scat/proxy-string) automatically masks passwords (`'***'`) and provides `.prepare_for(...)` adapters for popular networking libraries.
- **Declarative, DRY & Extensible**: Provider rules are defined in YAML with deep dictionary merging and pool inheritance (`extends`). Add or customize providers without code duplication.

---

## Support & Sponsorship

If `prostor` saves you time in your scraping or automation projects, consider supporting its development:

- [Support on Ko-fi](https://ko-fi.com/sergey_scat)
