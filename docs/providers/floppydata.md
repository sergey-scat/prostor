# FloppyData

**Enum:** `ProxyProviderName.FLOPPYDATA` (`"floppydata"`)

FloppyData routes Residential, Mobile (4G/5G), and Datacenter traffic through a single unified gateway (`geo.g-w.info`) using Smart Parameters in the username, with global state/city targeting, minute-based sticky TTL (`1m`–`60m`), `ip_lock` (`rotation-0`), and SOCKS5 UDP (Beta) support on Residential and Mobile pools.

!!! tip "Get Started with FloppyData"
    [Sign up for FloppyData →](https://floppydata.com?ref=3A3FCE62FC) *(affiliate link)*

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Session ID (8 chars) | 1m – 60m | ✅ (`rotation-0`) | `geo.g-w.info:10080` (HTTP), `:10443` (HTTPS), `:10800` (SOCKS5) |
| Mobile | `ProxyPoolType.MOBILE` | Session ID (8 chars) | 1m – 60m | ✅ (`rotation-0`) | `geo.g-w.info:10080` (HTTP), `:10443` (HTTPS), `:10800` (SOCKS5) |
| Datacenter | `ProxyPoolType.DATACENTER` | Session ID (8 chars) | 1m – 60m | ✅ (`rotation-0`) | `geo.g-w.info:10080` (HTTP), `:10443` (HTTPS), `:10800` (SOCKS5) |

!!! info "Static Proxy Lists"
    FloppyData also offers dedicated **Static (ISP & Datacenter)** proxies with their own assigned IP, port, and credentials (`GET /v2/proxy/static`). Export them and manage client-side rotation with [`StaticProxyPool`](../guides/static-pools.md).

---

## Supported Protocols

| Pool | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| Residential | ✅ | ✅ | ✅ | ✅* | ❌ |
| Mobile | ✅ | ✅ | ✅ | ✅* | ❌ |
| Datacenter | ✅ | ✅ | ✅ | ❌ | ❌ |

*\* UDP routing is in Beta and enabled via `extra_params={"udp": "1"}` with `protocol="socks5"` on Residential and Mobile pools only.*

---

## Targeting & Parameter Rules

- **Credentials:** Base usernames are automatically prefixed with `user-` (`user-<username>`). If your `username` already starts with `user-`, `prostor` avoids double-prefixing.
- **Residential & Mobile:** Support `country` (optional; random country if omitted), `state` (global short subdivision code, e.g. `CA`, `BY`), `city` (underscored Title Case, e.g. `New_York`), `asn` (numeric ASN without `AS` prefix), and `lifetime` (`1m`–`60m`).
- **Datacenter:** Supports `country`, `city`, and `lifetime` (`1m`–`60m`). `state`, `asn`, and `udp` are not supported.
- **Mutual Exclusions:** `state` and `city` cannot be combined (`incompatible_with: [city]`).
- **Rotation & Sticky:** Rotating requests (`sticky=False`) omit `session` and `rotation` tokens (rotating per request by default). Sticky sessions emit `-session-<8chars>`, explicit `lifetime` emits `-rotation-<minutes>` (`1`–`60`), and `ip_lock=True` emits `-rotation-0` (**incompatible with `lifetime`**).

---

## Provider-Specific Extra Parameters

| Parameter | Supported Pools | Values / Constraints | Notes |
|---|---|---|---|
| `type` | All | `"residential"`, `"mobile"`, `"datacenter"` (auto-set per pool) | Selects the rotating proxy pool (`-type-<pool>`). |
| `udp` | Residential, Mobile | `"1"` (requires `protocol="socks5"`) | Beta. Enables UDP forwarding over SOCKS5 (`-udp-1`). |

---

## Examples

=== "Rotating + City"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US", city="New York")
    print(proxy.url)
    # http://user-my_user-type-residential-country-US-city-New_York:my_pass@geo.g-w.info:10080
    ```

=== "Sticky + SOCKS5 + UDP"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.MOBILE,
        username="my_user",
        password="my_pass",
        protocol="socks5",
    )

    proxy = provider.get_sticky(
        lifetime="15m",
        country="US",
        state="CA",
        extra_params={"udp": "1"},
    )
    print(proxy.url)
    # socks5h://user-my_user-type-mobile-country-US-state-CA-session-8kQp2LmN-rotation-15-udp-1:my_pass@geo.g-w.info:10800
    ```

=== "Sticky + IP Lock"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.FLOPPYDATA,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(ip_lock=True, country="US")
    print(proxy.url)
    # http://user-my_user-type-residential-country-US-session-8kQp2LmN-rotation-0:my_pass@geo.g-w.info:10080
    ```

=== "Static Pool (StaticProxyPool)"

    ```python
    from prostor import RotationStrategy, StaticProxyPool

    # Load static ISP or Datacenter proxy list exported from FloppyData
    pool = StaticProxyPool.from_file("floppydata_static.txt", strategy=RotationStrategy.ROUND_ROBIN)
    proxy = pool.get_proxy()
    print(proxy.url)
    ```

---

## Official Resources

- [FloppyData Documentation](https://floppydata.com/docs/)
- [How Proxies Work](https://floppydata.com/docs/proxies/basics)
- [Proxy Parameters & Routing](https://floppydata.com/docs/proxies/parameters)
- [SOCKS5 Proxies & UDP Beta](https://floppydata.com/docs/proxies/socks5)
- [Mobile Proxies (4G / 5G)](https://floppydata.com/docs/proxies/mobile)
- [Technical Limits & Network Specs](https://floppydata.com/docs/proxies/limits)
- [Static (ISP & Datacenter) Proxies](https://floppydata.com/docs/guides/static-ips)
