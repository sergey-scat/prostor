# IPRoyal

**Enum:** `ProxyProviderName.IPROYAL` (`"iproyal"`)

IPRoyal provides a non-expiring Residential proxy pool with wide session lifetimes (1 second to 7 days), `ip_lock` (`killswitch-1`), regional presets, and streaming-optimized routing flags.

!!! tip "Get Started with IPRoyal"
    [Sign up for IPRoyal →](https://iproyal.com/?r=prostor) *(affiliate link)*

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Session ID (8 chars) | 1s – 7d | ✅ (`_killswitch-1`) | `geo.iproyal.com:12321` |

!!! info "Other Pools & Static Proxy Lists"
    - **Mobile (Rotating):** IPRoyal also offers rotating Mobile proxies, which are not yet configured in `RotatingProxyProvider` due to limited official documentation.
    - **Static Lists:** IPRoyal provides static **Datacenter**, **ISP**, and **Mobile** proxy lists — manage them in Python with [`StaticProxyPool`](../guides/static-pools.md).

---

## Supported Protocols

| Pool | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| Residential | ✅ | ✅ | ✅ | ❌ | ❌ |

---

## Alternative Hosts & Ports

- **Hosts:** `geo.iproyal.com` (single global gateway).
- **Ports:** Default is `12321` (HTTP/HTTPS/SOCKS5). IPRoyal also provides `32325` (default SOCKS5) and backup ports such as `11200` (HTTP/HTTPS) and `51200` (SOCKS5) if `12321` is blocked.

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.IPROYAL,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",
    password="my_pass",
    protocol="socks5",  # SOCKS5 - default protocol
    port_override=51200,  # Alternative SOCKS5 port
)
```

---

## Targeting & Parameter Rules

- **Geographic Targeting:** `continent` (`af`, `eu`, `na`, `sa`), `country`, `state` (**US only**), `city` (when `country="US"`, cities sharing names with states — `California`, `Delaware`, `Kansas`, `New York`, `Oklahoma`, `Oregon`, `Washington`, `Wyoming` — automatically receive the `city` suffix, e.g., `newyorkcity`).
- **Sticky Sessions:** 8-character session ID (`_session-<id>`), supports `lifetime` from **1 second** up to **7 days** (formatted optimally in HMS units).
- **IP Lock:** Supported via `ip_lock=True` (`_killswitch-1`) and **can be combined with `lifetime`**.
- **Mutual Exclusions:** `continent` is incompatible with `extra_params={"region": ...}`.

---

## Provider-Specific Extra Parameters

| Parameter | Supported Pools | Values / Rules | Notes |
|---|---|---|---|
| `region` | Residential | `africa`, `arabstates`, `asiapacific`, `europe`, `middleeast`, `northamerica`, `southlatinamerica` | Macro-region selector (incompatible with `continent`). |
| `isp` | Residential | ISP string | Targets specific internet service providers. |
| `geolocation` | Residential | Geolocation token | Alternative geolocation parameter. |
| `streaming` | Residential | `"1"` | Selects proxies optimized for video/streaming targets. |
| `skipispstatic` | Residential | `"1"` | Excludes static ISP ranges. |
| `skipipslist` | Residential | IP list / identifier | Excludes specific IPs or ranges. |
| `forcerandom` | Residential | `"1"` | Forces random exit-node selection. |

---

## Examples

=== "Rotating (US State)"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US", state="NY")
    print(proxy.url)
    # http://my_user:my_pass_country-us_state-newyork@geo.iproyal.com:12321
    ```

=== "Sticky + IP Lock + Streaming"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(
        ip_lock=True,
        lifetime="2h",
        country="US",
        city="New York",
        extra_params={"streaming": "1"},
    )
    print(proxy.url)
    # http://my_user:my_pass_country-us_city-newyorkcity_streaming-1_session-lFG3LxNj_killswitch-1_lifetime-2h@geo.iproyal.com:12321
    ```

=== "Static Pool (StaticProxyPool)"

    ```python
    from prostor import RotationStrategy, StaticProxyPool

    # Load static Datacenter, ISP, or Mobile proxy list exported from IPRoyal
    pool = StaticProxyPool.from_file("iproyal_static.txt", strategy=RotationStrategy.ROUND_ROBIN)
    proxy = pool.get_proxy()
    print(proxy.url)
    ```

---

## Official Resources

- [IPRoyal Documentation](https://docs.iproyal.com/)
- [Location Targeting](https://docs.iproyal.com/proxies/residential/proxy/location)
- [Rotation & Sticky Sessions](https://docs.iproyal.com/proxies/residential/proxy/rotation)
- [Protocols](https://docs.iproyal.com/proxies/residential/proxy/protocols)
