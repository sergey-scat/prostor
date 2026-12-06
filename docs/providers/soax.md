# SOAX

**Enum:** `ProxyProviderName.SOAX` (`"soax"`)

SOAX provides Residential and Mobile proxy pools via a single gateway (`proxy.soax.com:1337`), offering global state/city/ZIP/ASN targeting, flexible network pool mixing (`res`, `mob`, `res_mob`, `any`), request-count rotation (`rotate_requests`), and `ip_lock` (`-bind-node`).

!!! info "Official Website"
    Learn more at [soax.com →](https://soax.com)

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Session ID (8 chars) | 10s – 7d | ✅ (`-bind-node`) | `proxy.soax.com:1337` |
| Mobile | `ProxyPoolType.MOBILE` | Session ID (8 chars) | 10s – 7d | ✅ (`-bind-node`) | `proxy.soax.com:1337` |

---

## Supported Protocols

| Pool | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| Residential | ✅ | ✅ | ✅ | ✅ | ❌ |
| Mobile | ✅ | ✅ | ✅ | ✅ | ❌ |

---

## Alternative Hosts & Ports

- **Hosts:** `proxy.soax.com` (unified gateway).
- **Alternative Ports:** Default is `1337`; SOAX also supports multi-port configurations starting from `9000` (`9000`, `9001`, `9002`, ...) assigned in your dashboard.

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.SOAX,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username=None,
    password="my_pass",
    port_override=9000,
)
```

---

## Targeting & Parameter Rules

- **Geographic & Network:** Supports `country`, `state` (no US-only restriction), `city`, `zip_code`, and `asn` across both Residential and Mobile pools.
- **Sticky & IP Lock:** Supports `lifetime` (`rotate-timed_<seconds>`, **10 seconds – 7 days**) and `ip_lock=True` (`-bind-node`).
- **Mutual Exclusions:** `lifetime` is **incompatible with `ip_lock`**.

---

## Provider-Specific Extra Parameters

| Parameter | Supported Pools | Values / Constraints | Notes |
|---|---|---|---|
| `network` | Residential, Mobile | `"res"`, `"mob"`, `"res_mob"`, `"any"` | Defaults to `"res"` on Residential and `"mob"` on Mobile. |
| `isp` | Residential, Mobile | ISP string | Filters by ISP/mobile carrier. |
| `onerror` | Residential, Mobile | Error handling flag (**requires `sticky`**) | Controls failover behavior on node errors. |
| `prefer` | Residential, Mobile | `"lookalike"` (**requires `sticky`**) | Prefers lookalike fallback IPs on sticky sessions. |
| `rotate_requests` | Residential, Mobile | Request count (**requires `sticky`**, incompatible with `lifetime`) | Rotates IP after N requests (`rotate-requests_<N>`). |

---

## Examples

=== "Residential Rotating + Geo"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US", state="CA", city="Los Angeles")
    print(proxy.url)
    # http://network-res-country-us-region-california-city-los_angeles:my_pass@proxy.soax.com:1337
    ```

=== "Mobile Sticky + IP Lock + Network Mix"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.SOAX,
        proxy_pool=ProxyPoolType.MOBILE,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(
        ip_lock=True,
        country="US",
        extra_params={"network": "res_mob", "prefer": "lookalike"},
    )
    print(proxy.url)
    # http://network-res_mob-country-us-prefer-lookalike-session-ZmMfwMAs-bind-node:my_pass@proxy.soax.com:1337
    ```

---

## Official Resources

- [SOAX Documentation](https://developers.soax.com/)
- [Authentication Guide](https://developers.soax.com/getting-started/authentication)
- [Residential Proxies](https://developers.soax.com/proxies/residential)
- [Mobile Proxies](https://developers.soax.com/proxies/mobile)
