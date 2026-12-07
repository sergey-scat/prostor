# Rotating Proxies Guide

The primary entry point for generating rotating proxy connections is `RotatingProxyProvider`. This guide details all targeting parameters, session configurations, and introspection methods.

---

## Initializing `RotatingProxyProvider`

```python
from prostor import (
    ProxyPoolType,
    ProxyProviderName,
    ProxyServerProtocol,
    RotatingProxyProvider,
)

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.IPROYAL,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",                      # Optional for pools that omit 'user' (e.g. SOAX)
    password="my_pass",                      # Optional for pools that omit 'passw'
    protocol=ProxyServerProtocol.HTTP,       # Optional: default connection protocol
    lifetime=None,                           # Optional: default sticky session lifetime
    extra_params=None,                       # Optional: default provider-specific extra parameters
    host_override=None,                      # Optional: custom host override
    port_override=None,                      # Optional: custom rotating port override (1..65535)
    sticky_range=None,                       # Optional: sticky session ID or port range (min, max)
    strict=True,                             # Optional: validation strictness (default: True)
    remote_dns=True,                         # Optional: remote DNS for SOCKS5 proxies (default: True)
)

# Or load a custom provider YAML via RotatingProxyProvider.from_config(Path("custom.yaml"), proxy_pool, username, password, ...)
```

### Supported Proxy Pools

The `proxy_pool` parameter selects the pool of IP addresses:

- `ProxyPoolType.RESIDENTIAL` (`"residential"`): Real residential end-user IPs.
- `ProxyPoolType.MOBILE` (`"mobile"`): Cellular 3G/4G/5G mobile connections.
- `ProxyPoolType.DATACENTER` (`"datacenter"`): Cloud data center IPs.
- `ProxyPoolType.ISP` (`"isp"`): Static residential / ISP-assigned data center IPs.

If the requested provider does not support the chosen pool, `UnsupportedPoolError` is raised immediately.

---

## Targeting Parameters (`get_proxy` & `get_sticky`)

All parameters are **strictly keyword-only**.

### 1. Protocol (`protocol`)

- **Type**: `ProxyServerProtocol | str | None`
- **Default**: `provider.protocol` (defaults to `HTTP`)
- **Values**: `"http"`, `"https"`, `"socks5"` (case-insensitive)

```python
# Request SOCKS5 protocol (uses remote DNS / socks5h:// by default)
proxy = provider.get_proxy(protocol="socks5", country="US")
print(proxy.protocol)    # ProxyServerProtocol.SOCKS5
print(proxy.remote_dns)  # True
print(str(proxy))        # socks5h://...

# Disable remote DNS per call (or set remote_dns=False on RotatingProxyProvider)
proxy_local_dns = provider.get_proxy(protocol="socks5", country="US", remote_dns=False)
print(str(proxy_local_dns))  # socks5://...
```

For `SOCKS5`, `remote_dns` defaults to `True` (`socks5h://`) to prevent local DNS leaks and can be configured on `RotatingProxyProvider(..., remote_dns=...)` or overridden per call in `get_proxy(..., remote_dns=...)` / `get_sticky(..., remote_dns=...)`. For `HTTP` and `HTTPS`, `remote_dns` is always `False`.

> [!IMPORTANT]
> If a provider does not support the requested protocol (for example, WebShare does not support HTTPS), `UnsupportedParameterError` is raised, even in lenient mode.

> [!NOTE]
> SOCKS4 (`ProxyServerProtocol.SOCKS4` or `"socks4"`) is supported for static proxy lists via [`StaticProxyPool`](static-pools.md), but is not supported by rotating proxy provider gateways.

### 2. Sticky Mode (`sticky`)

- **Type**: `bool`
- **Default**: `False`

When `False`, the gateway rotates the outbound IP address on every request. When `True`, the library generates a persistent session:
- **Session ID strategy (`session_id` / `numeric_session_id`)**: Appends a random cryptographic alphanumeric or numeric token (`session-xxx`, `sessid.xxx`).
- **Port range strategy (`port_range`)**: Allocates a gateway port within the provider's designated port range (e.g. `8001–63000`).

For pools using `numeric_session_id` (e.g. WebShare) or `port_range` (e.g. OxyLabs/Decodo Datacenter & ISP), you can constrain the pool at initialization via `sticky_range`:
- For `numeric_session_id`: accepts `(min, max)` or integer `N` (interpreted as `(1, N)`).
- For `port_range`: accepts `(min, max)` or integer `N` (interpreted as `(min_port, N)` using the pool's configured `min_port`; raises `ConfigurationError` if `min_port` is unset) and validates bounds against `min_port..max_port` (falling back to `1..65535` when unset).
- Passing `sticky_range` on pools with `session_id` strategy or without sticky support raises `UnsupportedParameterError` when `strict=True` and emits `UnsupportedParameterWarning` (ignored) when `strict=False`.
- `port_override` overrides gateway ports from `ports` (used by rotating mode and token-based sticky sessions) and does **not** override sticky ports allocated via `port_range`.

Alternatively, use the convenience method `provider.get_sticky(...)`.

### 3. Strict IP Lock (`ip_lock`)

- **Type**: `bool`
- **Default**: `False`
- **Requires**: `sticky=True` (raises `ValidationError` otherwise)

Normally, sticky sessions keep the same IP address for the duration of the session. However, if the underlying exit node (peer host) disconnects, restarts, or becomes unreachable, proxy providers typically replace the exit node seamlessly in the background, rotating to a new IP address.

For anti-fraud sensitive tasks (e.g. account logins, financial operations, multi-step actions), an unexpected IP rotation during a session can cause instant account bans. Setting `ip_lock=True` forces the provider to lock the exit node strictly: if the node dies, the connection fails rather than silently rotating the IP.

```python
# Request hard sticky session with locked IP
proxy = provider.get_sticky(ip_lock=True, country="US")
```

#### Provider Support & Mechanisms

Providers implement IP locking using two declarative mechanisms:

1. **Alternative Session Key**:
   - **Decodo**: replaces `session` with `session_iplock` (`-session_iplock-AbC12345`).
   - **OxyLabs**: replaces `sessid` with `sessid_oneip` (`-sessid_oneip-AbC12345`).
   - **Evomi**: replaces `session` with `lockedsession` (`_lockedsession-AbC12345`).
2. **Session ID Suffix Flag**:
   - **SOAX**: appends `-bind-node` suffix (`-session-AbC12345-bind-node`).
   - **NodeMaven**: appends `-norotate-true` suffix (`-sid-AbC12345-norotate-true`).
   - **IPRoyal**: appends `_killswitch-1` suffix (`_session-AbC12345_killswitch-1`).

#### Lifetime Compatibility

Some providers prohibit combining `ip_lock` with explicit session lifetimes:
- **Forbid lifetime with IP lock**: Evomi, NodeMaven, SOAX (configured via `incompatible_with: [ip_lock]` on `lifetime`). In strict mode (`strict=True`), passing `lifetime` raises `UnsupportedParameterError`. In lenient mode (`strict=False`), `UnsupportedParameterWarning` is emitted and both parameters are kept as-is.
- **Permit lifetime with IP lock**: Decodo, OxyLabs, IPRoyal. `lifetime` parameters are formatted normally alongside the locked session token.

> [!WARNING]
> If `ip_lock=True` is requested on an unsupported provider or pool (e.g., PacketStream, WebShare, or Decodo ISP port-range pools), `UnsupportedParameterError` is raised in strict mode (`strict=True`). In lenient mode (`strict=False`), `UnsupportedParameterWarning` is emitted and a standard sticky session is generated.

### 4. Lifetime (`lifetime`)

- **Type**: `int | str | timedelta | None`
- **Default**: `provider.lifetime` (which defaults to `None`, omitting the lifetime parameter so the provider's service default applies).

Accepts:
- Integer minutes: `120`
- Duration strings: `"30s"`, `"15m"`, `"2h"`, `"1d"`, `"1w"`
- Python `datetime.timedelta(hours=2)`

```python
from datetime import timedelta

# All three produce the same 2-hour lifetime:
proxy1 = provider.get_sticky(lifetime=120)
proxy2 = provider.get_sticky(lifetime="2h")
proxy3 = provider.get_sticky(lifetime=timedelta(hours=2))
```

Providers enforce valid lifetime boundaries (e.g. DataImpulse allows 1m–120m, Decodo allows 1m–24h). In strict mode, specifying a value outside this range raises `UnsupportedParameterError`.

### 5. Continent (`continent`)

- **Type**: `Continent | str | None`
- **Default**: `None`
- **Values**: `AF` (`Africa`), `AN` (`Antarctica`), `AS` (`Asia`), `EU` (`Europe`), `NA` (`North America`), `OC` (`Oceania`), `SA` (`South America`) — case-insensitive.

Supported by OxyLabs (Residential, Mobile), Decodo (Residential, Mobile — excludes `AN`), Evomi (Residential, Mobile, Datacenter — excludes `AN`), and IPRoyal (Residential — `AF`, `EU`, `NA`, `SA` only).

```python
from prostor import Continent

proxy = provider.get_proxy(continent="Europe")
proxy = provider.get_proxy(continent=Continent.NA)
```

### 6. Country (`country`)

- **Type**: `str | Country | None`
- **Default**: `None`

Accepts ISO 3166-1 alpha-2 codes (`"US"`), alpha-3 codes (`"USA"`), full country names (`"United States"`), or `pycountry` Country instances. It is automatically resolved and formatted according to provider rules:

```python
proxy = provider.get_proxy(country="Germany")  # Resolved to DE
```

### 7. State / Region (`state`)

- **Type**: `str | Subdivision | None`
- **Default**: `None`
- **Requires**: `country` must be set (raises `ValidationError` otherwise).

Accepts subdivision short codes (`"NY"`), ISO 3166-2 codes (`"US-NY"`), full names (`"New York"`), or `pycountry` Subdivision instances.

```python
proxy = provider.get_proxy(country="US", state="California")
```

### 8. City (`city`)

- **Type**: `str | None`
- **Default**: `None`
- **Requires**: `country` must be set (raises `ValidationError` otherwise).

Cleaned and formatted according to provider specifications (e.g., `compact` as `newyork`, `underscore` as `new_york`, or `lowercase`).

```python
proxy = provider.get_proxy(country="US", city="Los Angeles")
```

### 9. Postal / ZIP Code (`zip_code`)

- **Type**: `str | int | None`
- **Default**: `None`
- **Requires**: `country` must be set (raises `ValidationError` otherwise).

Accepts alphanumeric strings (e.g., `"10001"`, `"SW1A 1AA"`) or positive integers.

```python
proxy = provider.get_proxy(country="US", zip_code="90210")
```

### 10. Autonomous System Number (`asn`)

- **Type**: `int | str | None`
- **Default**: `None`

Accepts integer ASN numbers (`15169`) or strings with an optional `"AS"` prefix (`"AS15169"`).

```python
proxy = provider.get_proxy(country="US", asn="AS15169")
```

### 11. Operating System Fingerprint (`os`)

- **Type**: `OSType | str | None`
- **Default**: `None`
- **Values**: `"windows"`, `"macos"`, `"linux"`, `"android"`, `"ios"`, or `OSType` enums.

Used by providers that support TCP/IP fingerprint matching to avoid detection by anti-bot systems:

```python
from prostor import OSType

proxy = provider.get_proxy(country="US", os=OSType.WINDOWS)
```

### 12. IP Version (`ip_version`)

- **Type**: `IPVersion | int | str | None`
- **Default**: `None`
- **Values**: `4`, `6`, `"4"`, `"6"`, `"ipv4"`, `"ipv6"`, or `IPVersion.IPV4` / `IPVersion.IPV6`.

Restricts exit nodes strictly to IPv4 or IPv6 when supported by the provider pool (OxyLabs Residential and Decodo Residential support `4` and `6`; NodeMaven Residential and Mobile support `4` only).

```python
from prostor import IPVersion

proxy = provider.get_proxy(country="US", ip_version=4)
proxy_v6 = provider.get_proxy(country="US", ip_version=IPVersion.IPV6)
```

### 13. Provider-Specific Extra Parameters (`extra_params`)

- **Type**: `Mapping[str, Any] | None`
- **Default**: `None`

Passes provider-specific extra targeting filters or flags that are outside the unified cross-provider API (such as SOAX `network` / `onerror` / `prefer`, Byteful `smartpath`, IPRoyal `streaming` / `region` / `isp`, or Evomi `http3` / `adblock`).

You can set defaults at initialization on `RotatingProxyProvider(..., extra_params={...})` and merge or override them per call in `get_proxy(extra_params={...})` or `get_sticky(extra_params={...})`:

```python
# Configure SOAX with combined residential+mobile network by default and fail-on-error per call
soax = RotatingProxyProvider(
    provider_name=ProxyProviderName.SOAX,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username=None,
    password="passw1",
    extra_params={"network": "res_mob"},
)
proxy = soax.get_proxy(
    sticky=True,
    country="US",
    extra_params={"onerror": "fail"},
)
# http://network-res_mob-country-us-onerror-fail-session-<8chars>:passw1@proxy.soax.com:1337
```

Unsupported extra parameters, `allowed_values` violations, missing `requires` dependencies, and `incompatible_with` conflicts raise `UnsupportedParameterError` when `strict=True`, or emit `UnsupportedParameterWarning` when `strict=False`.

---

## Provider Introspection

You can inspect the capabilities of a provider instance dynamically at runtime via `provider.capabilities` (`PoolCapabilities`):

```python
caps = provider.capabilities

# All parameter names supported by the selected provider and pool (main + extra)
print(caps.params)
# frozenset({'country', 'state', 'city', ...})

# Core cross-provider parameters supported by the pool
print(caps.main_params)
# frozenset({'country', 'state', 'city', ...})

# Provider-specific extra parameters supported by the pool (e.g., on IPRoyal Residential)
print(caps.extra_params)
# frozenset({'region', 'isp', 'geolocation', 'streaming', 'skipispstatic', 'skipipslist', 'forcerandom'})

# Tuple of supported protocols and pool types
print(caps.protocols)
# (<ProxyServerProtocol.HTTP: 'http'>, <ProxyServerProtocol.HTTPS: 'https'>, <ProxyServerProtocol.SOCKS5: 'socks5'>)
print(caps.pools)
# (<ProxyPoolType.RESIDENTIAL: 'residential'>,)

# Sticky, IP lock, lifetime, and range bounds support
print(caps.sticky_strategy, caps.supports_sticky, caps.supports_ip_lock)
print(caps.supports_lifetime, caps.min_lifetime, caps.max_lifetime, caps.sticky_range_bounds)

# Read-only view of default extra parameters (MappingProxyType)
print(soax.extra_params)
# {'network': 'res_mob'}

# Current default validation mode and SOCKS5 remote DNS setting
print(provider.strict, provider.remote_dns)
# True True

# Whether the provider was initialized via from_config()
print(provider.is_custom_provider)
# False
```
