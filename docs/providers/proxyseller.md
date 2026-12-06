# Proxy-Seller

**Enum:** `ProxyProviderName.PROXYSELLER` (`"proxyseller"`)

Proxy-Seller provides Residential proxies through a unified gateway (`res.proxy-seller.com:10000` for HTTP and SOCKS5; regional gateways can be configured via `host_override`) with country, city, ZIP, ASN targeting, and flexible session lifetimes.

!!! tip "Get Started with Proxy-Seller"
    [Sign up for Proxy-Seller →](https://proxy-seller.com/?partner=A29EF0BC2E704535) *(affiliate link)*

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Session ID (8 chars) | 1s – 24h | ❌ | `res.proxy-seller.com:10000` |

!!! info "Static Proxy Lists"
    Proxy-Seller also offers static **ISP** and **Mobile** proxy lists. Export them from your dashboard and manage rotation with [`StaticProxyPool`](../guides/static-pools.md).

---

## Supported Protocols

| Pool | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| Residential | ✅ | ❌ | ✅ | ✅ | ❌ |

---

## Alternative Hosts & Ports

- **Regional Gateways:** `res.proxy-seller.com` (Europe, default), `us.res.proxy-seller.com` (USA), and `asia.res.proxy-seller.com` (Asia).
- **Alternative Ports:** `10000–10999` (default `10000`; each port maps to an independent concurrent exit channel).

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.PROXYSELLER,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",
    password="my_pass",
    host_override="us.res.proxy-seller.com",
    port_override=10005,
)
```

---

## Targeting & Parameter Rules

- **Geographic Targeting:** `country`, `city`, and `zip_code` (`zip_code` **requires `country`**). `state` and `continent` are not supported.
- **Network Targeting:** `asn` is supported (`_asn_<number>`).
- **Sticky Sessions:** 8-character session ID (`_s_<id>`) with `lifetime` (`_ttl_<duration>`) between **1 second** and **24 hours**.

---

## Provider-Specific Extra Parameters

| Parameter | Supported Pools | Values / Format | Notes |
|---|---|---|---|
| `isp` | Residential | ISP string / token | Targets specific internet service providers. |
| `sd` | Residential | Subdivision code/token | Provider-specific subdivision filter (`_sd_<value>`). |

---

## Examples

=== "Rotating + ASN"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PROXYSELLER,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US", asn=7922)
    print(proxy.url)
    # http://my_user_c_US_asn_7922:my_pass@res.proxy-seller.com:10000
    ```

=== "Sticky + City + Extra"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PROXYSELLER,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(
        lifetime="15m",
        country="US",
        city="New York",
        extra_params={"sd": "1"},
    )
    print(proxy.url)
    # http://my_user_c_US_sd_1_city_New-York_s_tEKQT5EU_ttl_15m:my_pass@res.proxy-seller.com:10000
    ```

=== "Static Pool (StaticProxyPool)"

    ```python
    from prostor import RotationStrategy, StaticProxyPool

    # Load static ISP or Mobile proxy list exported from Proxy-Seller
    pool = StaticProxyPool.from_file("proxyseller_static.txt", strategy=RotationStrategy.ROUND_ROBIN)
    proxy = pool.get_proxy()
    print(proxy.url)
    ```

---

## Official Resources

- [Proxy-Seller Documentation](https://docs.proxy-seller.com/)
- [Residential Proxy Overview](https://docs.proxy-seller.com/api-v2/residential-proxy)
- [Connecting via Login Parameters](https://docs.proxy-seller.com/api-v2/residential-proxy/connect-target-via-login)
