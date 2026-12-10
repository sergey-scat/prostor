# Quickstart

This guide shows how to quickly get started with `prostor` in the most common scenarios.

---

## 1. Basic Rotating Proxy

In rotating mode (`sticky=False`, the default), the provider assigns a new external IP address for each HTTP request or connection:

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.IPROYAL,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_username",
    password="my_password",
)

# New IP on every request
proxy = provider.get_proxy(country="US")

print(proxy.url)
# http://my_username:my_password_country-us@geo.iproyal.com:12321
```

---

## 2. Sticky Session with Geographic Targeting

For workflows requiring persistent cookies or sessions (such as logins or multi-step checkout flows), use sticky sessions. You can call `get_proxy(sticky=True, ...)` or use the convenience method `get_sticky(...)`:

```python
proxy = provider.get_sticky(
    lifetime="2h",  # 2 hours (or 120, or timedelta(hours=2))
    country="US",
    state="NY",
    city="New York",
)

print(proxy.url)
# http://my_username:my_password_country-us_state-newyork_city-newyorkcity_session-A1b2C3d4_lifetime-2h@geo.iproyal.com:12321
```

---

## 3. Switching Providers with Zero Code Changes

Because all providers share the exact same facade and parameter normalization rules, switching providers requires changing only the initialization arguments:

=== "DataImpulse"

    ```python
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="di_user",
        password="di_password",
    )

    proxy = provider.get_sticky(country="US", city="New York", lifetime=60)
    print(proxy.url)
    # http://di_user__cr.us%3Bcity.newyork%3Bsessid.e84b2c1a%3Bsessttl.60:di_password@gw.dataimpulse.com:823
    ```

=== "Oxylabs"

    ```python
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.OXYLABS,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="oxylabs_user",
        password="oxylabs_password",
    )

    proxy = provider.get_sticky(country="US", city="New York", lifetime="30m")
    print(proxy.url)
    # http://customer-oxylabs_user-cc-US-city-new_york-sessid-m8N7b6V5-sesstime-30:oxylabs_password@pr.oxylabs.io:7777
    ```

---

## 4. Inspecting the Returned Proxy Object

`RotatingProxyProvider.get_proxy()` and `get_sticky()` return a `GeneratedProxy` object — a subclass of [`ProxyServer`](https://github.com/sergey-scat/proxy-string) (from [`proxy-string`](https://github.com/sergey-scat/proxy-string)) that exposes both connection details and the effective parameters actually applied:

```python
proxy = provider.get_sticky(ip_lock=True, country="US", lifetime="20m")

# Connection attributes (inherited from ProxyServer)
print(proxy.host)      # e.g., 'geo.iproyal.com'
print(proxy.port)      # e.g., 12321
print(proxy.username)  # e.g., 'my_username'
print(proxy.password)  # e.g., 'my_password_country-us_session-..._lifetime-20m_killswitch-1'
print(proxy.protocol)  # ProxyServerProtocol.HTTP

# Applied targeting & session metadata (on GeneratedProxy)
print(proxy.provider_name)  # ProxyProviderName.IPROYAL
print(proxy.proxy_pool)     # ProxyPoolType.RESIDENTIAL
print(proxy.base_username)  # e.g., 'my_username'
print(proxy.base_password)  # e.g., 'my_password' (masked as '***' in repr)
print(proxy.country)        # Country(alpha_2='US', ...)
print(proxy.sticky)         # True
print(proxy.ip_lock)        # True
print(proxy.lifetime)       # datetime.timedelta(seconds=1200)
print(proxy.session_id)     # e.g., 'OFfRFYaZ'

# Password is automatically masked in representations for safe logging
print(repr(proxy))
# GeneratedProxy(host='geo.iproyal.com', port=12321, ..., password='***', ...)
```
