# DataImpulse

**Enum:** `ProxyProviderName.DATAIMPULSE` (`"dataimpulse"`)

DataImpulse offers pay-as-you-go Residential, Mobile, and Datacenter pools with granular geo/ASN targeting, `geohash` filtering, and negative exclusion flags (`nocr`, `nostate`, `nocity`, `nozip`, `noasn`).

!!! tip "Get Started with DataImpulse"
    [Sign up for DataImpulse →](https://dataimpulse.com/?aff=4d3164d8-b6af-4603-976e-048161ae0b24) *(affiliate link)*

---

## Pools & Connection Summary

| Pool | Enum | Sticky Mode | Lifetime | IP Lock | Gateway (`host:port`) |
|---|---|---|---|---|---|
| Residential | `ProxyPoolType.RESIDENTIAL` | Session ID (8 chars) | 1m – 120m | ❌ | `gw.dataimpulse.com:823` (HTTP/S), `:824` (SOCKS5) |
| Mobile | `ProxyPoolType.MOBILE` | Session ID (8 chars) | 1m – 120m | ❌ | `gw.dataimpulse.com:823` (HTTP/S), `:824` (SOCKS5) |
| Datacenter | `ProxyPoolType.DATACENTER` | Session ID (8 chars) | 1m – 120m | ❌ | `gw.dataimpulse.com:823` (HTTP/S), `:824` (SOCKS5) |

---

## Supported Protocols

| Pool | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| Residential | ✅ | ✅ | ✅ | ✅* | ❌ |
| Mobile | ✅ | ✅ | ✅ | ✅* | ❌ |
| Datacenter | ✅ | ✅ | ✅ | ✅* | ❌ |

*\* UDP is disabled by default and requires KYC verification and manual enablement via support.*

---

## Alternative Hosts & Ports

- **Hosts:** `gw.dataimpulse.com` (recommended DNS gateway) or `74.81.81.81` (direct IP gateway). No separate regional hostnames are used.
- **Ports:** Fixed protocol ports (`823` for HTTP/HTTPS, `824` for SOCKS5).

```python
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.DATAIMPULSE,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",
    password="my_pass",
    host_override="74.81.81.81",  # Direct IP gateway
)
```

---

## Targeting & Parameter Rules

- **Geographic Targeting:** `country`, `state` (**US only**), `city`, `zip_code` (uniform across Residential, Mobile, and Datacenter).
- **Network Targeting:** `asn` is supported across all 3 pools and **requires `country`** to be specified.
- **Sticky Sessions:** 8-character session ID (`sessid`) with `lifetime` (`sessttl`) between **1 minute** and **120 minutes**.

---

## Provider-Specific Extra Parameters

| Parameter | Supported Pools | Allowed Values / Rules | Notes |
|---|---|---|---|
| `anon` | All | `"1"` | Enforces anonymous proxy selection. |
| `geohash` | All | Geohash string | Incompatible with `state`, `city`, `zip_code`. |
| `mingeopool` | All | Positive value | **Requires `geohash`**. |
| `nocr` | All | Country exclusion | Incompatible with `country`. |
| `nostate` | All | State exclusion | **Requires `country`**; incompatible with `state`. |
| `nocity` | All | City exclusion | **Requires `country`**; incompatible with `city`. |
| `nozip` | All | ZIP exclusion | **Requires `country`**; incompatible with `zip_code`. |
| `noasn` | All | ASN exclusion | Incompatible with `asn`. |

---

## Examples

=== "Rotating + ASN"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_proxy(country="US", asn=7018)
    print(proxy.url)
    # http://my_user__cr.us%3Basn.7018:my_pass@gw.dataimpulse.com:823
    ```

=== "Sticky + Extra Params"

    ```python
    from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="my_user",
        password="my_pass",
    )

    proxy = provider.get_sticky(
        lifetime=60,
        country="US",
        city="New York",
        extra_params={"anon": "1"},
    )
    print(proxy.url)
    # http://my_user__cr.us%3Bcity.newyork%3Banon.1%3Bsessid.Bb24V0lk%3Bsessttl.60:my_pass@gw.dataimpulse.com:823
    ```

---

## Official Resources

- [DataImpulse Documentation](https://docs.dataimpulse.com/)
- [Proxy Parameters](https://docs.dataimpulse.com/proxies/parameters)
- [Connection Hosts](https://docs.dataimpulse.com/proxies/connection-hosts)
- [Session Interval](https://docs.dataimpulse.com/proxies/parameters/session-interval)
