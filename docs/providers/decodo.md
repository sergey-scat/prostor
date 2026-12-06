# Decodo

**Enum:** `ProxyProviderName.DECODO` (`"decodo"`)

Decodo covers all four proxy pools (`Residential`, `Mobile`, `Datacenter`, `ISP`) with OS and IPv4/IPv6 targeting on Residential, `ip_lock` on Residential/Mobile, and port-range sticky routing on Datacenter/ISP.

!!! info "Official Website"
    Learn more at [decodo.com →](https://decodo.com)

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Session ID (8 chars) | 1m – 24h | ✅ (`session_iplock`) | `gate.decodo.com:7000` |
| Mobile | `ProxyPoolType.MOBILE` | Session ID (8 chars) | 1m – 24h | ✅ (`session_iplock`) | `gate.decodo.com:7000` |
| Datacenter | `ProxyPoolType.DATACENTER` | Port Range (`10001–63000`) | ❌ | ❌ | `dc.decodo.com:10000` (sticky: `10001–63000`) |
| ISP | `ProxyPoolType.ISP` | Port Range (`10001–63000`) | ❌ | ❌ | `isp.decodo.com:10000` (sticky: `10001–63000`) |

!!! info "Static Proxy Lists"
    Decodo also offers static **Datacenter** and **ISP** proxy lists. Export them from your dashboard and manage rotation with [`StaticProxyPool`](../guides/static-pools.md).

---

## Supported Protocols

| Pool | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| Residential | ✅ | ✅ | ✅ | ✅ | ✅ |
| Mobile | ✅ | ✅ | ✅ | ✅ | ❌ |
| Datacenter | ✅ | ✅ | ✅ | ✅ | ❌ |
| ISP | ✅ | ✅ | ✅ | ✅ | ❌ |

---

## Alternative Hosts & Ports

- **Regional Endpoints:** In addition to `gate.decodo.com`, Decodo provides regional/country subdomains such as `us.decodo.com`, `eu.decodo.com`, `de.decodo.com`, `jp.decodo.com`, and `in.decodo.com`.
- **Alternative Ports:** Rotating port `10000` (on regional endpoints) and sticky port range `10001–29999` (regional) / `10001–49999` (global).

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.DECODO,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",
    password="my_pass",
    host_override="us.decodo.com",
    port_override=10000,
)
```

---

## Targeting & Parameter Rules

- **Residential:** Supports `continent` (`af`, `as`, `eu`, `na`, `oc`, `sa`), `country`, `state` (**US only**), `city`, `zip_code` (**US only**), `asn`, `os` (`windows`, `macos`, `linux`, `android`, `ios`), `ip_version` (`"4"`, `"6"`), `lifetime` (1m – 24h), and `ip_lock`.
- **Mobile:** Same geo/ASN/lifetime/`ip_lock` capabilities as Residential, without `os` and `ip_version`.
- **Datacenter & ISP:** Support `country`, `state` (**US only**), `city`, `asn`. Sticky sessions use port allocation in `10001–63000` (customizable via `sticky_range`).
- **Mutual Exclusions:**
  - `asn` is incompatible with geo filters (`country`, `state`, `city`, `zip_code`, `continent`, `geohash`).
  - On Datacenter/ISP, `state` is also incompatible with `city` and `asn`.

---

## Provider-Specific Extra Parameters

| Parameter | Supported Pools | Values / Rules | Notes |
|---|---|---|---|
| `geohash` | Residential, Mobile | Geohash string | Incompatible with `country`, `state`, `city`, `zip_code`, `asn`, `continent`. |
| `ip` | Datacenter, ISP | IP address string | Targets a specific dedicated IP from your pool. |

---

## Examples

=== "Residential Rotating (OS + IPv6)"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US", os="macos", ip_version=6)
    print(proxy.url)
    # http://user-my_user-country-us-os-macos-ipv-6:my_pass@gate.decodo.com:7000
    ```

=== "Residential Sticky + IP Lock"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(ip_lock=True, lifetime="1h", country="US", city="Chicago")
    print(proxy.url)
    # http://user-my_user-country-us-city-chicago-session_iplock-m6LjXwgk-sessionduration-60:my_pass@gate.decodo.com:7000
    ```

=== "Datacenter Port-Range Sticky"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DECODO,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(country="DE")
    print(proxy.url)
    # http://user-my_user-country-de:my_pass@dc.decodo.com:36282
    ```

=== "Static Pool (StaticProxyPool)"

    ```python
    from prostor import RotationStrategy, StaticProxyPool

    # Load static Datacenter or ISP proxy list exported from Decodo
    pool = StaticProxyPool.from_file("decodo_static.txt", strategy=RotationStrategy.ROUND_ROBIN)
    proxy = pool.get_proxy()
    print(proxy.url)
    ```

---

## Official Resources

- [Decodo Documentation](https://help.decodo.com/)
- [Residential Advanced Parameters](https://help.decodo.com/docs/residential-proxy-advanced-parameters)
- [Residential Sticky Sessions](https://help.decodo.com/docs/residential-proxy-custom-sticky-sessions)
- [Datacenter Session Types](https://help.decodo.com/docs/datacenter-pay-per-gb-proxy-session-types)
