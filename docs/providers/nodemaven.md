# NodeMaven

**Enum:** `ProxyProviderName.NODEMAVEN` (`"nodemaven"`)

NodeMaven provides high-IP-quality Residential and Mobile proxies with built-in IP quality filtering (`filter="medium"`), `speed="fast"`, IPv4 enforcement (`ip_version=4`), and strict `ip_lock` (`-norotate-true`).

!!! tip "Exclusive NodeMaven Discounts for `prostor` Users"
    [Sign up for NodeMaven →](https://nodemaven.com/?a_aid=prostor) *(affiliate link)*

    - Code `PROSTOR35` — **35% off** Mobile & Residential proxies
    - Code `PROSTOR25` — **25% off** ISP proxies

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Session ID (8 chars) | 1m – 24h | ✅ (`-norotate-true`) | `gate.nodemaven.com:8080` (HTTP), `:1080` (SOCKS5) |
| Mobile | `ProxyPoolType.MOBILE` | Session ID (8 chars) | 1m – 24h | ✅ (`-norotate-true`) | `gate.nodemaven.com:8080` (HTTP), `:1080` (SOCKS5) |

!!! info "Static Proxy Lists"
    NodeMaven also offers static **ISP** proxy lists. Export them from your dashboard and manage rotation with [`StaticProxyPool`](../guides/static-pools.md).

---

## Supported Protocols

| Pool | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| Residential | ✅ | ❌ | ✅ | ✅* | ❌ |
| Mobile | ✅ | ❌ | ✅ | ❌ | ❌ |

*\* Requires enabling the **Enable UDP support** toggle in the NodeMaven dashboard for Residential SOCKS5.*

---

## Alternative Hosts & Ports

- **Hosts:** `gate.nodemaven.com` (single global gateway).
- **Alternative Port Ranges:**
  - **HTTP:** `8080` (default), `8080–9080`, `32000–33000`
  - **SOCKS5:** `1080` (default), `1080–2080`, `42000–43000`

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.NODEMAVEN,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",
    password="my_pass",
    port_override=32005,  # Alternative HTTP port in 32000–33000
)
```

---

## Targeting & Parameter Rules

- **Geographic Targeting:** `country`, `state` (no US-only restriction), `city`, `zip_code` (**US only**).
- **Network:** `ip_version` supports `"4"` (`4` / `'ipv4'`) only (`ipv4-true` flag).
- **Sticky & IP Lock:** Supports `lifetime` (`ttl`, **1m – 24h**) and `ip_lock=True` (`-norotate-true`). Note that `lifetime` is **incompatible with `ip_lock`** on NodeMaven.

---

## Provider-Specific Extra Parameters

| Parameter | Supported Pools | Values / Default | Notes |
|---|---|---|---|
| `isp` | Residential, Mobile | ISP string | Filters exit nodes by ISP/carrier. |
| `filter` | Residential, Mobile | `"medium"` | Controls NodeMaven IP quality filter strictness. |
| `speed` | Residential, Mobile | `"fast"` | Prioritizes low-latency nodes. |
| `type` | Mobile | `"mobile"` (default) | Automatically injected on Mobile pool (`-type-mobile`). |

---

## Examples

=== "Residential Rotating + IPv4"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US", ip_version=4)
    print(proxy.url)
    # http://my_user-country-us-ipv4-true:my_pass@gate.nodemaven.com:8080
    ```

=== "Mobile Sticky + IP Lock + Quality Filter"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.NODEMAVEN,
        proxy_pool=ProxyPoolType.MOBILE,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(
        ip_lock=True,
        country="US",
        city="Austin",
        extra_params={"speed": "fast", "filter": "medium"},
    )
    print(proxy.url)
    # http://my_user-country-us-city-austin-type-mobile-sid-SXoLV8j3-filter-medium-speed-fast-norotate-true:my_pass@gate.nodemaven.com:8080
    ```

=== "Static Pool (StaticProxyPool)"

    ```python
    from prostor import RotationStrategy, StaticProxyPool

    # Load static ISP proxy list exported from NodeMaven
    pool = StaticProxyPool.from_file("nodemaven_isp.txt", strategy=RotationStrategy.ROUND_ROBIN)
    proxy = pool.get_proxy()
    print(proxy.url)
    ```

---

## Official Resources

- [NodeMaven Documentation](https://docs.nodemaven.com/)
- [Proxy String Format](https://docs.nodemaven.com/residential-mobile/proxy-string)
- [ISP & ZIP Targeting](https://docs.nodemaven.com/residential-mobile/isp-and-zip-targeting)
- [IP Filter Modes](https://docs.nodemaven.com/residential-mobile/ip-filter-modes)
