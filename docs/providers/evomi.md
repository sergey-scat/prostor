# Evomi

**Enum:** `ProxyProviderName.EVOMI` (`"evomi"`)

Evomi offers Residential, Mobile, and Datacenter pools with dedicated TLS hosts (`*.evomi-proxy.com`) for HTTPS, `ip_lock` across all pools, and the richest set of expert routing flags (14 `extra_params` including `http3`, `udp`, `adblock`, `latency`, `fraudscore`, and response `cache`).

!!! tip "Get Started with Evomi"
    [Sign up for Evomi →](https://evomi.com?p=BIZ1SE6CYP) *(affiliate link)*

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Session ID (8 chars) | 1m – 24h | ✅ (`lockedsession`) | `rp.evomi.com:1000` (HTTP), `rp.evomi-proxy.com:1001` (HTTPS), `rp.evomi.com:1002` (SOCKS5) |
| Mobile | `ProxyPoolType.MOBILE` | Session ID (8 chars) | 1m – 24h | ✅ (`lockedsession`) | `mp.evomi.com:3000` (HTTP), `mp.evomi-proxy.com:3001` (HTTPS), `mp.evomi.com:3002` (SOCKS5) |
| Datacenter | `ProxyPoolType.DATACENTER` | Session ID (8 chars) | 1m – 24h | ✅ (`lockedsession`) | `dcp.evomi.com:2000` (HTTP), `dcp.evomi-proxy.com:2001` (HTTPS), `dcp.evomi.com:2002` (SOCKS5) |

!!! info "Static Proxy Lists"
    Evomi also offers static **ISP** proxy lists. Export them from your dashboard and manage rotation with [`StaticProxyPool`](../guides/static-pools.md).

---

## Supported Protocols

| Pool | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| Residential | ✅ | ✅ | ✅ | ✅* | ❌ |
| Mobile | ✅ | ✅ | ✅ | ❌ | ❌ |
| Datacenter | ✅ | ✅ | ✅ | ❌ | ❌ |

*\* Enabled on Residential via `extra_params={"udp": "1"}` with `protocol="socks5"`.*

---

## Alternative Hosts & Ports

- **Hosts:** Pool-specific gateways (`rp.evomi.com`, `mp.evomi.com`, `dcp.evomi.com` for HTTP/SOCKS5; `*.evomi-proxy.com` for HTTPS TLS).
- **Ports:** Fixed protocol ports per pool (`1000–1002` Residential, `3000–3002` Mobile, `2000–2002` Datacenter). Use `host_override` / `port_override` only for custom endpoints:

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.EVOMI,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",
    password="my_pass",
    host_override="rp.evomi.com",
    port_override=1001,
)
```

---

## Targeting & Parameter Rules

- **Residential:** Supports `continent` (`af`, `as`, `eu`, `na`, `oc`, `sa`), `country`, `state`, `city`, `zip_code` (no US restriction), `asn`, `os` (mapped to Evomi device filter).
- **Mobile:** Supports `continent`, `country`, `state`, `city`.
- **Datacenter:** Supports `continent` and `country`.
- **Mutual Exclusions:** `lifetime` is **incompatible with `ip_lock`** across all 3 Evomi pools (`lockedsession` cannot be combined with `lifetime`).

---

## Provider-Specific Extra Parameters

| Parameter | Supported Pools | Values / Constraints | Notes |
|---|---|---|---|
| `geosource` | All | `"ipapi"`, `"maxmind"` | Selects IP geolocation database. |
| `isp` | Residential, Mobile | ISP name string | Filters by ISP/carrier. |
| `adblock` | Residential | `"1"` | Blocks ads and trackers at gateway level. |
| `http3` | Residential | `"1"` (requires `protocol="socks5"`) | Enables HTTP/3 support over SOCKS5. |
| `udp` | Residential | `"1"` (requires `protocol="socks5"`) | Enables UDP forwarding over SOCKS5. |
| `cache` | Residential | Cache mode (incompatible with `socks5`) | Enables HTTP response caching. |
| `cacheduration` | Residential | Duration (requires `cache`) | Sets cached response TTL. |
| `cacheignoreheader` | Residential | `"1"` (requires `cache`) | Ignores origin cache-control headers. |
| `mode` | Residential | `"speed"`, `"quality"` | Balances latency vs. IP trust score. |
| `latency` | Residential | Max latency threshold | Filters exit nodes by latency. |
| `fraudscore` | Residential | Max fraud score | Filters exit nodes by fraud score. |
| `activesince` | Residential | Uptime filter | Targets nodes active since given period. |
| `maxtimeout` | Residential | Timeout threshold | Sets upstream timeout limit. |
| `extended` | Residential | `"1"` | Incompatible with expert filters (`asn`, `zip_code`, `os`, `latency`, `fraudscore`, `isp`, `http3`, `udp`, `geosource`, `cache*`, `maxtimeout`, `adblock`, `mode`). |

---

## Examples

=== "Rotating + OS"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="DE", city="Berlin", os="windows")
    print(proxy.url)
    # http://my_user:my_pass_country-DE_city-berlin_device-windows@rp.evomi.com:1000
    ```

=== "Sticky + IP Lock + Adblock"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(
        ip_lock=True,
        country="US",
        extra_params={"adblock": "1", "geosource": "maxmind"},
    )
    print(proxy.url)
    # http://my_user:my_pass_country-US_lockedsession-6Qs3DY4n_geosource-maxmind_adblock-1@rp.evomi.com:1000
    ```

=== "Static Pool (StaticProxyPool)"

    ```python
    from prostor import RotationStrategy, StaticProxyPool

    # Load static ISP proxy list exported from Evomi
    pool = StaticProxyPool.from_file("evomi_isp.txt", strategy=RotationStrategy.ROUND_ROBIN)
    proxy = pool.get_proxy()
    print(proxy.url)
    ```

---

## Official Resources

- [Evomi Documentation](https://docs.evomi.com/)
- [Residential Geo-Targeting](https://docs.evomi.com/proxy-instructions/residential-proxies/geo-targetting/)
- [Residential Expert Settings](https://docs.evomi.com/proxy-instructions/residential-proxies/expert-settings/)
- [Mobile & Datacenter Setup](https://docs.evomi.com/proxy-instructions/mobile-proxies/how-to-connect/)
