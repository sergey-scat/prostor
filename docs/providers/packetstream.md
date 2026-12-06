# PacketStream

**Enum:** `ProxyProviderName.PACKETSTREAM` (`"packetstream"`)

PacketStream offers a straightforward, budget-friendly Residential proxy pool with country-level targeting, session-ID sticky sessions, and dedicated ports per protocol.

!!! tip "Get Started with PacketStream"
    [Sign up for PacketStream →](https://packetstream.io/?psr=8s7wvgpa2z) *(affiliate link)*

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Session ID (8 chars) | ❌ | ❌ | `proxy.packetstream.io:31112` (HTTP), `:31111` (HTTPS), `:31113` (SOCKS5) |

---

## Supported Protocols

| Pool | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| Residential | ✅ | ✅ | ✅ | ❌ | ❌ |

---

## Alternative Hosts & Ports

- **Hosts:** `proxy.packetstream.io` (single global gateway).
- **Ports:** Fixed protocol ports (`31112` HTTP, `31111` HTTPS, `31113` SOCKS5). Use `host_override` / `port_override` only for custom endpoints:

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.PACKETSTREAM,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",
    password="my_pass",
    host_override="proxy.packetstream.io",
    port_override=31112,
)
```

---

## Targeting & Parameter Rules

- **Geographic Targeting:** `country` only (`state`, `city`, `zip_code`, `continent` are not supported).
- **Sticky Sessions:** Supported via 8-character session ID (`_session-<id>`) in password modifiers; custom `lifetime` and `ip_lock` are not supported.
- **Extra Parameters:** None.

---

## Examples

=== "Rotating (HTTP)"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US")
    print(proxy.url)
    # http://my_user:my_pass_country-US@proxy.packetstream.io:31112
    ```

=== "Sticky (HTTPS)"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(country="GB", protocol="https")
    print(proxy.url)
    # https://my_user:my_pass_country-GB_session-t2rZhIiB@proxy.packetstream.io:31111
    ```

---

## Official Resources

- [PacketStream Documentation](https://packetstream.io/docs/)
- [Endpoints & Authentication](https://packetstream.io/docs/endpoints-authentication/)
- [Rotation & Sticky Sessions](https://packetstream.io/docs/rotation-sticky-sessions/)
- [Country Targeting](https://packetstream.io/docs/country-targeting/)
