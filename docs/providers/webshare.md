# WebShare

**Enum:** `ProxyProviderName.WEBSHARE` (`"webshare"`)

WebShare provides Residential, Datacenter, and ISP proxy pools via backbone gateways (`p.webshare.io`) using numeric session IDs (`numeric_session_id`) for sticky sessions and explicit `-rotate` flags for per-request rotation.

!!! tip "Get Started with WebShare"
    [Sign up for WebShare →](https://www.webshare.io/?referral_code=358msnl766yi) *(affiliate link — includes a **free tier with 10 Datacenter proxies**)*

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Numeric Session ID (`1..99999999`) | ❌ | ❌ | `p.webshare.io:80` (HTTP), `:1080` (SOCKS5) |
| Datacenter | `ProxyPoolType.DATACENTER` | Numeric Session ID (`sticky_range`) | ❌ | ❌ | `p.webshare.io:80` (HTTP), `:1080` (SOCKS5) |
| ISP | `ProxyPoolType.ISP` | Numeric Session ID (`sticky_range`) | ❌ | ❌ | `p.webshare.io:80` (HTTP), `:1080` (SOCKS5) |

!!! info "Static Proxy Lists"
    WebShare also offers static **Datacenter** and **ISP** proxy lists. Export them from your dashboard and manage rotation with [`StaticProxyPool`](../guides/static-pools.md).

---

## Supported Protocols

| Pool | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| Residential | ✅ | ❌ | ✅ | ❌ | ❌ |
| Datacenter | ✅ | ❌ | ✅ | ❌ | ❌ |
| ISP | ✅ | ❌ | ✅ | ❌ | ❌ |

---

## Alternative Hosts & Ports

- **Hosts:** `p.webshare.io` (or a dedicated Gateway IP address from your WebShare dashboard if the domain is blocked).
- **Alternative Ports:** `80` (default HTTP), `1080` (default SOCKS5), `3128` (alternative HTTP), and `9999–19999` (dynamic alternative ports).

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.WEBSHARE,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",
    password="my_pass",
    port_override=3128,  # Alternative HTTP port
)
```

---

## Targeting & Parameter Rules

- **Residential:** Supports `country`, `state` (**US only**), `city`, `zip_code` (**US only**), and `asn`.
  - **Mutual Exclusions:** `asn` is incompatible with all geo parameters (`country`, `state`, `city`, `zip_code`); `state` is incompatible with `city` and `zip_code`; `city` is incompatible with `zip_code`.
- **Datacenter & ISP:** Support `country` targeting only.
- **Sticky Sessions:** Uses numeric session IDs. For **Datacenter** and **ISP** pools, you must specify `sticky_range` when initializing `RotatingProxyProvider` — passing the number of purchased proxies is sufficient (e.g. `sticky_range=10` for `1..10`, or a `(min_id, max_id)` tuple).
- **Extra Parameters:** None.

---

## Examples

=== "Residential Rotating (US State)"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US", state="NY")
    print(proxy.url)
    # http://my_user-us-state_new_york-rotate:my_pass@p.webshare.io:80
    ```

=== "Datacenter Numeric Sticky Range"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    # For Datacenter and ISP pools, pass the number of proxies (e.g. 10 on the free tier)
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="my_user",
        password="my_pass",
        sticky_range=10,
    )

    proxy = provider.get_sticky(country="US")
    print(proxy.url)
    # http://my_user-us-7:my_pass@p.webshare.io:80
    ```

=== "Static Pool (StaticProxyPool)"

    ```python
    from prostor import RotationStrategy, StaticProxyPool

    # Load static Datacenter or ISP proxy list exported from WebShare
    pool = StaticProxyPool.from_file("webshare_static.txt", strategy=RotationStrategy.ROUND_ROBIN)
    proxy = pool.get_proxy()
    print(proxy.url)
    ```

---

## Official Resources

- [WebShare Help Center](https://help.webshare.io/)
- [Proxy Connection API Docs](https://apidocs.webshare.io/proxy-connection)
- [Backbone Connection Guide](https://help.webshare.io/en/articles/9658025-how-to-connect-through-a-backbone-connection)
- [Rotating Residential Endpoint Generator](https://help.webshare.io/en/articles/16310718-endpoint-generator-rotating-residential)
