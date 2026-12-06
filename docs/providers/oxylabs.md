# OxyLabs

**Enum:** `ProxyProviderName.OXYLABS` (`"oxylabs"`)

OxyLabs covers all four pools (`Residential`, `Mobile`, `Datacenter`, `ISP`) at enterprise scale, supporting OS and IPv4/IPv6 targeting on Residential, `ip_lock` (`sessid_oneip`) on Residential/Mobile, and dynamic port-range sticky sessions (`8001–63000`) on Datacenter/ISP.

!!! tip "Exclusive OxyLabs Discount for `prostor` Users"
    [Sign up for OxyLabs →](https://oxylabs.go2cloud.org/aff_c?offer_id=7&aff_id=2905) *(affiliate link)*

    - Code `PROSTOR` — **30% off** your first-month subscription (new users)

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Session ID (8 chars) | 1m – 24h | ✅ (`sessid_oneip`) | `pr.oxylabs.io:7777` |
| Mobile | `ProxyPoolType.MOBILE` | Session ID (8 chars) | 1m – 24h | ✅ (`sessid_oneip`) | `pr.oxylabs.io:7777` |
| Datacenter | `ProxyPoolType.DATACENTER` | Port Range (`8001–63000`) | ❌ | ❌ | `dc.oxylabs.io:8000` (sticky: `8001–63000`) |
| ISP | `ProxyPoolType.ISP` | Port Range (`8001–63000`) | ❌ | ❌ | `isp.oxylabs.io:8000` (sticky: `8001–63000`) |

!!! info "Static Proxy Lists"
    OxyLabs also offers static **ISP** proxy lists. Export them from your dashboard and manage rotation with [`StaticProxyPool`](../guides/static-pools.md).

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

- **Regional & SOCKS5/UDP Endpoints:** In addition to `pr.oxylabs.io`, OxyLabs provides country-specific endpoints (e.g. `us-pr.oxylabs.io`, `de-pr.oxylabs.io`, `gb-pr.oxylabs.io`) and a dedicated SOCKS5/UDP endpoint (`socks.pr.oxylabs.io:7777` for HTTP/3 QUIC).
- **Alternative Ports:** Regional endpoints support sticky port ranges (`10000` / `10001–49999`, or `20000`/`30000` depending on country).

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.OXYLABS,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",
    password="my_pass",
    host_override="us-pr.oxylabs.io",
    port_override=10000,
)
```

---

## Targeting & Parameter Rules

- **Residential:** Supports `continent` (`af`, `an`, `as`, `eu`, `na`, `oc`, `sa`), `country`, `state` (**US only**), `city`, `zip_code` (**US only**), `asn`, `os` (`windows`, `macos`, `linux`, `android`, `ios`), `ip_version` (`"4"`, `"6"`), `lifetime` (1m – 24h), and `ip_lock`.
- **Mobile:** Supports `continent`, `country`, `state` (**US only**), `city`, `asn`, `lifetime` (1m – 24h), and `ip_lock`.
- **Datacenter & ISP:** Support `country` targeting and port-range sticky sessions (`8001–63000`, customizable via `sticky_range`).
- **IP Lock & Lifetime:** `ip_lock=True` (`sessid_oneip`) can be combined with `lifetime`.

---

## Provider-Specific Extra Parameters

| Parameter | Supported Pools | Values / Constraints | Notes |
|---|---|---|---|
| `geohash` | Residential | Geohash string | Incompatible with `continent`, `country`, `state`, `city`, `zip_code`, `geohash_fallback`. |
| `geohash_fallback` | Residential | Fallback geohash | Incompatible with `continent`, `country`, `state`, `city`, `zip_code`, `geohash`. |

---

## Examples

=== "Residential Rotating (OS + IPv4)"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US", os="windows", ip_version=4)
    print(proxy.url)
    # http://customer-my_user-cc-US-platform-windows-ipversion-4:my_pass@pr.oxylabs.io:7777
    ```

=== "Residential Sticky + IP Lock"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(ip_lock=True, lifetime="30m", country="US", city="New York")
    print(proxy.url)
    # http://customer-my_user-cc-US-city-new_york-sessid_oneip-4BCkon6J-sesstime-30:my_pass@pr.oxylabs.io:7777
    ```

=== "Datacenter Port-Range Sticky"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(country="DE")
    print(proxy.url)
    # http://user-my_user-country-DE:my_pass@dc.oxylabs.io:30283
    ```

=== "Static Pool (StaticProxyPool)"

    ```python
    from prostor import RotationStrategy, StaticProxyPool

    # Load static ISP proxy list exported from OxyLabs
    pool = StaticProxyPool.from_file("oxylabs_isp.txt", strategy=RotationStrategy.ROUND_ROBIN)
    proxy = pool.get_proxy()
    print(proxy.url)
    ```

---

## Official Resources

- [OxyLabs Documentation](https://developers.oxylabs.io/)
- [Residential Proxies Overview](https://developers.oxylabs.io/products/proxies/residential-proxies)
- [Residential Session Control](https://developers.oxylabs.io/products/proxies/residential-proxies/session-control)
- [ISP & Datacenter Rotation](https://developers.oxylabs.io/products/proxies/isp-proxies/proxy-rotation)
