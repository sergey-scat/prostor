# Byteful

**Enum:** `ProxyProviderName.BYTEFUL` (`"byteful"`)

Byteful provides Residential and Mobile proxy pools with shared port `8000` across HTTP, HTTPS, and SOCKS5, built-in OS fingerprinting (`windows`, `linux`, `android`), and `smartpath` routing.

!!! tip "Get Started with Byteful"
    [Sign up for Byteful →](https://byteful.com/?ref=prostor) *(affiliate link)*

---

## Pools & Connection Summary

| Pool | Enum | Protocols | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | HTTP, HTTPS, SOCKS5 | Session ID (8 chars) | 1m – 24h | ❌ | `residential.byteful.com:8000` |
| Mobile | `ProxyPoolType.MOBILE` | HTTP, HTTPS, SOCKS5 | Session ID (8 chars) | 1m – 24h | ❌ | `mobile.byteful.com:8000` |

!!! info "Static Proxy Lists"
    Byteful also offers static **Datacenter** and **ISP** proxy lists. Export them from your dashboard and manage rotation with [`StaticProxyPool`](../guides/static-pools.md).

---

## Targeting & Parameter Rules

- **Geographic Targeting:** `country`, `state` (**US only**), `city`, `zip_code` (supported on both Residential and Mobile pools).
- **Network & Device:** `asn` (numeric or `AS` prefix), `os` (allowed values: `windows`, `linux`, `android` — `macos` and `ios` are not supported).
- **Sticky Sessions:** Uses 8-character session IDs (`_s_<id>`) and optional TTL duration (`_ttl_<duration>`) between **1 minute** and **24 hours**.

---

## Provider-Specific Extra Parameters

| Parameter | Supported Pools | Style / Values | Notes |
|---|---|---|---|
| `smartpath` | Residential, Mobile | `key_only` flag (`True`) | Enables Byteful SmartPath routing optimization (`_smartpath`). |

---

## Examples

=== "Rotating + OS"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US", os="windows")
    print(proxy.url)
    # http://my_user_c_us_os_windows:my_pass@residential.byteful.com:8000
    ```

=== "Mobile Sticky + SmartPath"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.MOBILE,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(
        lifetime="30m",
        country="US",
        state="FL",
        city="Miami",
        extra_params={"smartpath": True},
    )
    print(proxy.url)
    # http://my_user_c_us_state_florida_city_miami_smartpath_s_4CbkypxR_ttl_30m:my_pass@mobile.byteful.com:8000
    ```

=== "Static Pool (StaticProxyPool)"

    ```python
    from prostor import RotationStrategy, StaticProxyPool

    # Load static Datacenter or ISP proxy list exported from Byteful
    pool = StaticProxyPool.from_file("byteful_static.txt", strategy=RotationStrategy.ROUND_ROBIN)
    proxy = pool.get_proxy()
    print(proxy.url)
    ```

---

## Official Resources

- [Byteful Docs Index](https://documentation.byteful.com/llms.txt)
- [Generating Residential Proxies](https://documentation.byteful.com/general/generating-residential-proxies.md)
- [Generating Mobile Proxies](https://documentation.byteful.com/general/generating-mobile-proxies.md)
- [Using SmartPath](https://documentation.byteful.com/general/using-smartpath.md)
