<p align="center">
  <img src="https://raw.githubusercontent.com/sergey-scat/prostor/main/assets/logo_light.png#gh-light-mode-only" alt="prostor logo" width="256">
  <img src="https://raw.githubusercontent.com/sergey-scat/prostor/main/assets/logo_dark.png#gh-dark-mode-only" alt="prostor logo" width="256">
</p>

> **PROSTOR** (`PRO`xy `ST`ring `OR`chestrator) — *Universal rotating proxy adapter and connection engine for Python.*

[![PyPI version](https://img.shields.io/pypi/v/prostor.svg)](https://pypi.org/project/prostor/)
[![Python Version](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/sergey-scat/prostor/blob/main/LICENSE)
[![Tests](https://img.shields.io/badge/tests-1127%20passed-success.svg)](https://github.com/sergey-scat/prostor)
[![Coverage](https://img.shields.io/badge/coverage-100%25-brightgreen.svg)](https://github.com/sergey-scat/prostor)
[![Documentation](https://img.shields.io/badge/docs-MkDocs-blue.svg)](https://sergey-scat.github.io/prostor/)

Generate rotating and sticky proxy connection strings across **12 major proxy providers** with one unified API. Switch providers in seconds with **zero changes** to your scraping or browser automation code.

- **Zero-Code Provider Switching:** Change `provider_name` and credentials — keep all geo, sticky, and client logic intact.
- **Strict or Graceful Validation:** Fail fast on unsupported options (`strict=True`), or degrade gracefully with warnings (`strict=False`).
- **ISO 3166 Geo & Network Targeting:** Country, state, city, ZIP, continent, ASN, OS fingerprinting, and strict `ip_lock=True`.
- **Client-Ready Output:** Returns log-safe [`ProxyServer`](https://github.com/sergey-scat/proxy-string) objects with `.prepare_for("requests" | "playwright" | ...)` adapters.
- **Static Pools Included:** Thread-safe `StaticProxyPool` with round-robin/random rotation and dead-proxy quarantine.
- **Declarative & Zero I/O:** YAML-driven configs, pool inheritance (`extends`), custom YAML loading, and `attrs`/`cattrs` speed.

---

## Without vs. With `prostor`

Every proxy provider invents its own incompatible auth syntax:

```text
# IPRoyal (modifiers in password, underscore delimiter)
http://user:pass_country-us_city-newyorkcity_session-A1b2C3d4_lifetime-1h@geo.iproyal.com:12321

# DataImpulse (modifiers in username, "__" + ";" + "." delimiters)
http://user__cr.us;city.newyork;sessid.e84b2c1a;sessttl.60:pass@gw.dataimpulse.com:823

# Oxylabs ("customer-" prefix, "cc-US", "sessid", "sesstime" in minutes)
http://customer-user-cc-US-city-new_york-sessid-m8N7b6V5-sesstime-60:pass@pr.oxylabs.io:7777
```

With `prostor`, your code stays identical across all of them:

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

# Switch between IPROYAL, DATAIMPULSE, OXYLABS, EVOMI, etc. right here:
provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.OXYLABS,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_username",
    password="my_password",
)

proxy = provider.get_sticky(lifetime="1h", country="US", city="New York")
```

---

## Installation & Quickstart

```bash
uv add prostor   # or: pip install prostor
```

```python
import requests
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.IPROYAL,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_username",
    password="my_password",
)

proxy = provider.get_sticky(
    lifetime="2h",  # int minutes, "30s" / "2h" / "1d", or timedelta
    country="US",
    state="NY",
    city="New York",
)

response = requests.get(
    "https://httpbin.org/ip", proxies=proxy.prepare_for("requests"), timeout=10
)
```

> Also need client-side rotation for downloaded proxy lists (`StaticProxyPool`), `httpx`/`aiohttp`/`Playwright`/`Selenium` examples, lenient fallback (`strict=False`), or custom YAML providers? See the [Full Documentation](https://sergey-scat.github.io/prostor/).

---

## Supported Providers & Partner Deals

> *Disclosure: Some provider links below are affiliate links. Signing up through them helps support `prostor` at no extra cost to you.*

> **Exclusive Discounts for `prostor` Users:**
> - [**OxyLabs**](https://oxylabs.go2cloud.org/aff_c?offer_id=7&aff_id=2905) — use code `PROSTOR` for **30% off** your first month (new users)
> - [**NodeMaven**](https://nodemaven.com/?a_aid=prostor) — use `PROSTOR35` for **35% off** Mobile & Residential, or `PROSTOR25` for **25% off** ISP proxies

### 1. Quick Pick & Offers

| Provider | Rotating Pools | Static Pools | Best For | Offer / Link |
|---|---|---|---|---|
| [**OxyLabs**](https://oxylabs.go2cloud.org/aff_c?offer_id=7&aff_id=2905) | Res, Mob, DC, ISP | ISP | Enterprise scale, all 4 pools, `ip_lock` & port-range sticky | Code `PROSTOR` (**30% off** 1st mo) |
| [**NodeMaven**](https://nodemaven.com/?a_aid=prostor) | Res, Mob | ISP | High IP quality, IPv4 filtering & `ip_lock` | `PROSTOR35` (**35% off** Res/Mob)<br>`PROSTOR25` (**25% off** ISP) |
| [**Evomi**](https://evomi.com?p=BIZ1SE6CYP) | Res, Mob, DC | ISP | Deepest filtering (14 extra flags: HTTP/3, adblock, latency, cache) | [Get started →](https://evomi.com?p=BIZ1SE6CYP) |
| [**DataImpulse**](https://dataimpulse.com/?aff=4d3164d8-b6af-4603-976e-048161ae0b24) | Res, Mob, DC | — | Pay-as-you-go pricing, geohash & exclusion filters (`nocr`, `noasn`) | [Get started →](https://dataimpulse.com/?aff=4d3164d8-b6af-4603-976e-048161ae0b24) |
| [**IPRoyal**](https://iproyal.com/?r=prostor) | Res, Mob* | DC, ISP, Mob | Non-expiring residential traffic, `ip_lock` & streaming presets | [Get started →](https://iproyal.com/?r=prostor) |
| [**Byteful**](https://byteful.com/?ref=prostor) | Res, Mob | DC, ISP | OS fingerprinting (`windows`/`linux`/`android`) + `smartpath` | [Get started →](https://byteful.com/?ref=prostor) |
| [**Proxy-Seller**](https://proxy-seller.com/?partner=A29EF0BC2E704535) | Res | ISP, Mob | Simple single-gateway setup with city, ZIP & ASN targeting | [Get started →](https://proxy-seller.com/?partner=A29EF0BC2E704535) |
| [**WebShare**](https://www.webshare.io/?referral_code=358msnl766yi) | Res, DC, ISP | DC, ISP | High-volume Datacenter/ISP & numeric sticky ranges | [Get started →](https://www.webshare.io/?referral_code=358msnl766yi) |
| [**PacketStream**](https://packetstream.io/?psr=8s7wvgpa2z) | Res | — | Minimalist budget residential proxies (country targeting) | [Get started →](https://packetstream.io/?psr=8s7wvgpa2z) |
| [**FloppyData**](https://floppydata.com?ref=3A3FCE62FC) | Res, Mob, DC | DC, ISP | Single gateway (`geo.g-w.info`), global state/city, `ip_lock` & SOCKS5 UDP beta | [Get started →](https://floppydata.com?ref=3A3FCE62FC) |
| [Decodo](https://decodo.com) | Res, Mob, DC, ISP | DC, ISP | Full pool coverage, OS/IPv6 targeting & port-range sticky | [Website](https://decodo.com) |
| [SOAX](https://soax.com) | Res, Mob | — | Flexible network switching (`res_mob`) & request-count rotation | [Website](https://soax.com) |

*`Rotating Pools` work via `RotatingProxyProvider`; `Static Pools` (exported IP lists) work via `StaticProxyPool`.<br> \* IPRoyal Mobile rotating proxies are available from the provider, but not yet configured in `RotatingProxyProvider` due to limited official documentation.*

### 2. Technical Capabilities Matrix

| Provider | Country<br>State<br>City<br>ZIP | Continent | ASN | OS | IPv | Sticky | Lifetime | IP Lock | Extra Params |
|---|---|---|---|---|---|---|---|---|---|
| [**Byteful**](https://byteful.com/?ref=prostor) | ✅<br>✅†<br>✅<br>✅ | ❌ | ✅ | ✅ | ❌ | Session ID | ✅ | ❌ | 1 |
| [**DataImpulse**](https://dataimpulse.com/?aff=4d3164d8-b6af-4603-976e-048161ae0b24) | ✅<br>✅†<br>✅<br>✅ | ❌ | ✅ | ❌ | ❌ | Session ID | ✅ | ❌ | 8 |
| [Decodo](https://decodo.com) | ✅<br>✅†<br>✅<br>✅*† | ✅* | ✅ | ✅* | ✅* | ID / Port | ✅* | ✅* | 1 |
| [**Evomi**](https://evomi.com?p=BIZ1SE6CYP) | ✅<br>✅\*<br>✅\*<br>✅* | ✅ | ✅* | ✅* | ❌ | Session ID | ✅ | ✅ | 14 |
| [**FloppyData**](https://floppydata.com?ref=3A3FCE62FC) | ✅<br>✅\*<br>✅<br>❌ | ❌ | ✅* | ❌ | ❌ | Session ID | ✅ | ✅ | 2* |
| [**IPRoyal**](https://iproyal.com/?r=prostor) | ✅<br>✅†<br>✅<br>❌ | ✅ | ❌ | ❌ | ❌ | Session ID | ✅ | ✅ | 7 |
| [**NodeMaven**](https://nodemaven.com/?a_aid=prostor) | ✅<br>✅<br>✅<br>✅† | ❌ | ❌ | ❌ | ✅ | Session ID | ✅ | ✅ | 4 |
| [**OxyLabs**](https://oxylabs.go2cloud.org/aff_c?offer_id=7&aff_id=2905) | ✅<br>✅\*†<br>✅\*<br>✅* | ✅* | ✅* | ✅* | ✅* | ID / Port | ✅* | ✅* | 2 |
| [**PacketStream**](https://packetstream.io/?psr=8s7wvgpa2z) | ✅<br>❌<br>❌<br>❌ | ❌ | ❌ | ❌ | ❌ | Session ID | ❌ | ❌ | 0 |
| [**Proxy-Seller**](https://proxy-seller.com/?partner=A29EF0BC2E704535) | ✅<br>❌<br>✅<br>✅ | ❌ | ✅ | ❌ | ❌ | Session ID | ✅ | ❌ | 2 |
| [SOAX](https://soax.com) | ✅<br>✅<br>✅<br>✅ | ❌ | ✅ | ❌ | ❌ | Session ID | ✅ | ✅ | 5 |
| [**WebShare**](https://www.webshare.io/?referral_code=358msnl766yi) | ✅<br>✅\*†<br>✅\*<br>✅*† | ❌ | ✅* | ❌ | ❌ | Numeric ID | ❌ | ❌ | 0 |

*\* Availability varies by proxy pool (e.g., Residential vs. Datacenter/ISP).<br> † Restricted to US only.<br> See the [Supported Providers Reference](https://sergey-scat.github.io/prostor/providers/) for supported protocols (`HTTP`, `HTTPS`, `SOCKS5 TCP/UDP`, `MASQUE`), pool-level details, `extra_params`, and lifetime bounds.*

---

## Documentation

Explore the full [MkDocs Documentation](https://sergey-scat.github.io/prostor/):

- [Getting Started & Installation](https://sergey-scat.github.io/prostor/getting-started/installation/)
- [Rotating Proxies & Targeting Guide](https://sergey-scat.github.io/prostor/guides/rotating-proxies/) (lifetimes, `ip_lock`, `extra_params`)
- [Provider Switching & Strict Mode](https://sergey-scat.github.io/prostor/guides/provider-switching/) (`strict=True` vs. `strict=False`)
- [Static Proxy Pools (`StaticProxyPool`)](https://sergey-scat.github.io/prostor/guides/static-pools/) (rotation, quarantine, thread safety)
- [Client Integrations](https://sergey-scat.github.io/prostor/guides/integrations/) (`requests`, `httpx`, `aiohttp`, `Playwright`, `Selenium`)
- [Custom Providers, YAML `extends` & Converters](https://sergey-scat.github.io/prostor/guides/custom-providers/)
- [Supported Providers Reference](https://sergey-scat.github.io/prostor/providers/) & [API Reference](https://sergey-scat.github.io/prostor/reference/api/provider/)

---

## Support & Sponsorship

If `prostor` saves you time in your scraping or automation projects, consider supporting its development:

- [Support on Ko-fi](https://ko-fi.com/sergey_scat)
- Use the partner links and promo codes above when signing up with proxy providers

## License & Author

Licensed under the [MIT License](https://github.com/sergey-scat/prostor/blob/main/LICENSE) · Created by **Sergey Scat** ([@sergey-scat](https://github.com/sergey-scat) · [py.unicaps@gmail.com](mailto:py.unicaps@gmail.com))
