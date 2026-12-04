# WebShare

**Enum:** `ProxyProviderName.WEBSHARE` (`"webshare"`)

WebShare provides Residential, Datacenter, and ISP proxy pools via backbone gateways (`p.webshare.io`) using numeric session IDs (`numeric_session_id`) for sticky sessions and explicit `-rotate` flags for per-request rotation.

!!! tip "Get Started with WebShare"
    [Sign up for WebShare →](https://www.webshare.io/?referral_code=358msnl766yi) *(affiliate link)*

---

## Pools & Connection Summary

| Pool | Enum | Protocols | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | HTTP, SOCKS5 | Numeric Session ID (`1..99999999`) | ❌ | ❌ | `p.webshare.io:80` (HTTP), `:1080` (SOCKS5) |
| Datacenter | `ProxyPoolType.DATACENTER` | HTTP, SOCKS5 | Numeric Session ID (`sticky_range`) | ❌ | ❌ | `p.webshare.io:80` (HTTP), `:1080` (SOCKS5) |
| ISP | `ProxyPoolType.ISP` | HTTP, SOCKS5 | Numeric Session ID (`sticky_range`) | ❌ | ❌ | `p.webshare.io:80` (HTTP), `:1080` (SOCKS5) |

!!! info "Static Proxy Lists"
    WebShare also offers static **Datacenter** and **ISP** proxy lists. Export them from your dashboard and manage rotation with [`StaticProxyPool`](../guides/static-pools.md).

---

## Targeting & Parameter Rules

- **Residential:** Supports `country`, `state` (**US only**), `city`, `zip_code` (**US only**), and `asn`.
  - **Mutual Exclusions:** `asn` is incompatible with all geo parameters (`country`, `state`, `city`, `zip_code`); `state` is incompatible with `city` and `zip_code`; `city` is incompatible with `zip_code`.
- **Datacenter & ISP:** Support `country` targeting only.
- **Sticky Sessions:** Uses numeric session IDs. On Datacenter and ISP pools, pass `sticky_range=(min_id, max_id)` or `sticky_range=max_id` when initializing `RotatingProxyProvider`.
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

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.WEBSHARE,
        proxy_pool=ProxyPoolType.DATACENTER,
        username="my_user",
        password="my_pass",
        sticky_range=(1, 100),
    )

    proxy = provider.get_sticky(country="US")
    print(proxy.url)
    # http://my_user-us-96:my_pass@p.webshare.io:80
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

- [WebShare Docs Index](https://help.webshare.io/llms.txt)
- [Proxy Connection API Docs](https://apidocs.webshare.io/proxy-connection)
- [Backbone Connection Guide](https://help.webshare.io/en/articles/9658025-how-to-connect-through-a-backbone-connection)
- [Rotating Residential Endpoint Generator](https://help.webshare.io/en/articles/16310718-endpoint-generator-rotating-residential)
