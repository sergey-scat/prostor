# Supported Providers

`prostor` ships with built-in declarative YAML configurations for **12 rotating proxy providers** across Residential, Mobile, Datacenter, and ISP pools.

!!! note "Affiliate Disclosure"
    Some provider links on this page and individual provider pages are affiliate links. Signing up through them helps support the maintenance of `prostor` at no extra cost to you.

!!! tip "Exclusive Discounts for `prostor` Users"
    - [**OxyLabs**](https://oxylabs.go2cloud.org/aff_c?offer_id=7&aff_id=2905) — use promo code `PROSTOR` for **30% off** your first-month subscription (new users)
    - [**NodeMaven**](https://nodemaven.com/?a_aid=prostor) — use `PROSTOR35` for **35% off** Mobile & Residential proxies, or `PROSTOR25` for **25% off** ISP proxies

---

## Quick Pick & Partner Offers

Click any provider name to view its full capability card, pool hosts/ports, parameter constraints, `extra_params`, and ready-to-run code examples.

| Provider | Enum | Rotating Pools | Static Pools | Best For | Offer / Partner Link |
|---|---|---|---|---|---|
| [Byteful](byteful.md) | `byteful` | Res, Mob | DC, ISP | OS fingerprinting (`windows`/`linux`/`android`) + `smartpath` | [Sign up →](https://byteful.com/?ref=prostor) |
| [DataImpulse](dataimpulse.md) | `dataimpulse` | Res, Mob, DC | — | Pay-as-you-go pricing, geohash & exclusion filters (`nocr`, `noasn`) | [Sign up →](https://dataimpulse.com/?aff=4d3164d8-b6af-4603-976e-048161ae0b24) |
| [Decodo](decodo.md) | `decodo` | Res, Mob, DC, ISP | DC, ISP | Full 4-pool coverage, OS/IPv6 targeting & port-range sticky | [Website →](https://decodo.com) |
| [Evomi](evomi.md) | `evomi` | Res, Mob, DC | ISP | Deepest filtering (14 extra flags: HTTP/3, adblock, latency, cache) | [Sign up →](https://evomi.com?p=BIZ1SE6CYP) |
| [FloppyData](floppydata.md) | `floppydata` | Res, Mob, DC | DC, ISP | Single gateway (`geo.g-w.info`), global state/city, `ip_lock` & SOCKS5 UDP beta | [Sign up →](https://floppydata.com?ref=3A3FCE62FC) |
| [IPRoyal](iproyal.md) | `iproyal` | Res, Mob* | DC, ISP, Mob | Non-expiring residential traffic, `ip_lock` & streaming presets | [Sign up →](https://iproyal.com/?r=prostor) |
| [NodeMaven](nodemaven.md) | `nodemaven` | Res, Mob | ISP | High IP quality, IPv4 filtering & `ip_lock` | `PROSTOR35` (**35% off** Res/Mob)<br>`PROSTOR25` (**25% off** ISP) |
| [OxyLabs](oxylabs.md) | `oxylabs` | Res, Mob, DC, ISP | ISP | Enterprise scale, all 4 pools, `ip_lock` & port-range sticky | `PROSTOR` (**30% off** 1st mo) |
| [PacketStream](packetstream.md) | `packetstream` | Res | — | Minimalist budget residential proxies (country targeting) | [Sign up →](https://packetstream.io/?psr=8s7wvgpa2z) |
| [Proxy-Seller](proxyseller.md) | `proxyseller` | Res | ISP, Mob | Simple single-gateway setup with city, ZIP & ASN targeting | [Sign up →](https://proxy-seller.com/?partner=A29EF0BC2E704535) |
| [SOAX](soax.md) | `soax` | Res, Mob | — | Flexible network switching (`res_mob`) & request-count rotation | [Website →](https://soax.com) |
| [WebShare](webshare.md) | `webshare` | Res, DC, ISP | DC, ISP | High-volume Datacenter/ISP & numeric sticky ranges | [Sign up →](https://www.webshare.io/?referral_code=358msnl766yi) |

*`Rotating Pools` work via `RotatingProxyProvider`; `Static Pools` (exported proxy lists) work via [`StaticProxyPool`](../guides/static-pools.md).*<br>
*\* IPRoyal Mobile rotating proxies are available from the provider, but not yet configured in `RotatingProxyProvider` due to limited official documentation.*

---

## Supported Protocols

> *Note: `RotatingProxyProvider` currently generates connection strings for `HTTP`, `HTTPS`, and `SOCKS5` (`TCP`). `SOCKS5 (UDP)` and `MASQUE` reflect native provider-side gateway capabilities.*<br>
> *\* Availability depends on proxy pool or requires manual enablement (e.g. DataImpulse requires KYC approval; NodeMaven Residential requires dashboard toggle).*

| Provider | HTTP | HTTPS | SOCKS5 (TCP) | SOCKS5 (UDP) | MASQUE |
|---|---|---|---|---|---|
| [Byteful](byteful.md) | ✅ | ✅ | ✅ | ✅* | ❌ |
| [DataImpulse](dataimpulse.md) | ✅ | ✅ | ✅ | ✅* | ❌ |
| [Decodo](decodo.md) | ✅ | ✅ | ✅ | ✅ | ✅* |
| [Evomi](evomi.md) | ✅ | ✅ | ✅ | ✅* | ❌ |
| [FloppyData](floppydata.md) | ✅ | ✅ | ✅ | ✅* | ❌ |
| [IPRoyal](iproyal.md) | ✅ | ✅ | ✅ | ❌ | ❌ |
| [NodeMaven](nodemaven.md) | ✅ | ❌ | ✅ | ✅* | ❌ |
| [OxyLabs](oxylabs.md) | ✅ | ✅ | ✅ | ✅ | ✅* |
| [PacketStream](packetstream.md) | ✅ | ✅ | ✅ | ❌ | ❌ |
| [Proxy-Seller](proxyseller.md) | ✅ | ❌ | ✅ | ✅ | ❌ |
| [SOAX](soax.md) | ✅ | ✅ | ✅ | ✅ | ❌ |
| [WebShare](webshare.md) | ✅ | ❌ | ✅ | ❌ | ❌ |

---

## Technical Capabilities by Pool

> *† Restricted to US (`country="US"`) only.*

### Residential Pool

All 12 built-in providers support the `ProxyPoolType.RESIDENTIAL` pool.

#### Geo Targeting

| Provider | Continent | Country | State | City | ZIP |
|---|---|---|---|---|---|
| [Byteful](byteful.md) | ❌ | ✅ | ✅† | ✅ | ✅ |
| [DataImpulse](dataimpulse.md) | ❌ | ✅ | ✅† | ✅ | ✅ |
| [Decodo](decodo.md) | ✅ | ✅ | ✅† | ✅ | ✅† |
| [Evomi](evomi.md) | ✅ | ✅ | ✅ | ✅ | ✅ |
| [FloppyData](floppydata.md) | ❌ | ✅ | ✅ | ✅ | ❌ |
| [IPRoyal](iproyal.md) | ✅ | ✅ | ✅† | ✅ | ❌ |
| [NodeMaven](nodemaven.md) | ❌ | ✅ | ✅ | ✅ | ✅† |
| [OxyLabs](oxylabs.md) | ✅ | ✅ | ✅† | ✅ | ✅† |
| [PacketStream](packetstream.md) | ❌ | ✅ | ❌ | ❌ | ❌ |
| [Proxy-Seller](proxyseller.md) | ❌ | ✅ | ❌ | ✅ | ✅ |
| [SOAX](soax.md) | ❌ | ✅ | ✅ | ✅ | ✅ |
| [WebShare](webshare.md) | ❌ | ✅ | ✅† | ✅ | ✅† |

#### Other Parameters

| Provider | ASN | OS | IPv | Lifetime | IP Lock | Extra Params |
|---|---|---|---|---|---|---|
| [Byteful](byteful.md) | ✅ | ✅ | ❌ | 1m – 24h | ❌ | 1 |
| [DataImpulse](dataimpulse.md) | ✅ | ❌ | ❌ | 1m – 120m | ❌ | 8 |
| [Decodo](decodo.md) | ✅ | ✅ | ✅ | 1m – 24h | ✅ | 1 |
| [Evomi](evomi.md) | ✅ | ✅ | ❌ | 1m – 24h | ✅ | 14 |
| [FloppyData](floppydata.md) | ✅ | ❌ | ❌ | 1m – 60m | ✅ | 2 |
| [IPRoyal](iproyal.md) | ❌ | ❌ | ❌ | 1s – 7d | ✅ | 7 |
| [NodeMaven](nodemaven.md) | ❌ | ❌ | ✅ | 1m – 24h | ✅ | 3 |
| [OxyLabs](oxylabs.md) | ✅ | ✅ | ✅ | 1m – 24h | ✅ | 2 |
| [PacketStream](packetstream.md) | ❌ | ❌ | ❌ | ❌ | ❌ | 0 |
| [Proxy-Seller](proxyseller.md) | ✅ | ❌ | ❌ | 1s – 24h | ❌ | 2 |
| [SOAX](soax.md) | ✅ | ❌ | ❌ | 10s – 7d | ✅ | 5 |
| [WebShare](webshare.md) | ✅ | ❌ | ❌ | ❌ | ❌ | 0 |

### Mobile Pool

8 providers support the `ProxyPoolType.MOBILE` pool.

#### Geo Targeting

| Provider | Continent | Country | State | City | ZIP |
|---|---|---|---|---|---|
| [Byteful](byteful.md) | ❌ | ✅ | ✅† | ✅ | ✅ |
| [DataImpulse](dataimpulse.md) | ❌ | ✅ | ✅† | ✅ | ✅ |
| [Decodo](decodo.md) | ✅ | ✅ | ✅† | ✅ | ✅† |
| [Evomi](evomi.md) | ✅ | ✅ | ✅ | ✅ | ❌ |
| [FloppyData](floppydata.md) | ❌ | ✅ | ✅ | ✅ | ❌ |
| [NodeMaven](nodemaven.md) | ❌ | ✅ | ✅ | ✅ | ✅† |
| [OxyLabs](oxylabs.md) | ✅ | ✅ | ✅† | ✅ | ❌ |
| [SOAX](soax.md) | ❌ | ✅ | ✅ | ✅ | ✅ |

#### Other Parameters

| Provider | ASN | OS | IPv | Lifetime | IP Lock | Extra Params |
|---|---|---|---|---|---|---|
| [Byteful](byteful.md) | ✅ | ✅ | ❌ | 1m – 24h | ❌ | 1 |
| [DataImpulse](dataimpulse.md) | ✅ | ❌ | ❌ | 1m – 120m | ❌ | 8 |
| [Decodo](decodo.md) | ✅ | ❌ | ❌ | 1m – 24h | ✅ | 1 |
| [Evomi](evomi.md) | ❌ | ❌ | ❌ | 1m – 24h | ✅ | 2 |
| [FloppyData](floppydata.md) | ✅ | ❌ | ❌ | 1m – 60m | ✅ | 2 |
| [NodeMaven](nodemaven.md) | ❌ | ❌ | ✅ | 1m – 24h | ✅ | 4 |
| [OxyLabs](oxylabs.md) | ✅ | ❌ | ❌ | 1m – 24h | ✅ | 0 |
| [SOAX](soax.md) | ✅ | ❌ | ❌ | 10s – 7d | ✅ | 5 |

### Datacenter Pool

6 providers support the `ProxyPoolType.DATACENTER` pool.

#### Geo Targeting

| Provider | Continent | Country | State | City | ZIP |
|---|---|---|---|---|---|
| [DataImpulse](dataimpulse.md) | ❌ | ✅ | ✅† | ✅ | ✅ |
| [Decodo](decodo.md) | ❌ | ✅ | ✅† | ✅ | ❌ |
| [Evomi](evomi.md) | ✅ | ✅ | ❌ | ❌ | ❌ |
| [FloppyData](floppydata.md) | ❌ | ✅ | ❌ | ✅ | ❌ |
| [OxyLabs](oxylabs.md) | ❌ | ✅ | ❌ | ❌ | ❌ |
| [WebShare](webshare.md) | ❌ | ✅ | ❌ | ❌ | ❌ |

#### Other Parameters

| Provider | ASN | OS | IPv | Lifetime | IP Lock | Extra Params |
|---|---|---|---|---|---|---|
| [DataImpulse](dataimpulse.md) | ✅ | ❌ | ❌ | 1m – 120m | ❌ | 8 |
| [Decodo](decodo.md) | ✅ | ❌ | ❌ | ❌ | ❌ | 1 |
| [Evomi](evomi.md) | ❌ | ❌ | ❌ | 1m – 24h | ✅ | 1 |
| [FloppyData](floppydata.md) | ❌ | ❌ | ❌ | 1m – 60m | ✅ | 1 |
| [OxyLabs](oxylabs.md) | ❌ | ❌ | ❌ | ❌ | ❌ | 0 |
| [WebShare](webshare.md) | ❌ | ❌ | ❌ | ❌ | ❌ | 0 |

### ISP Pool

3 providers support the `ProxyPoolType.ISP` pool.

#### Geo Targeting

| Provider | Continent | Country | State | City | ZIP |
|---|---|---|---|---|---|
| [Decodo](decodo.md) | ❌ | ✅ | ✅† | ✅ | ❌ |
| [OxyLabs](oxylabs.md) | ❌ | ✅ | ❌ | ❌ | ❌ |
| [WebShare](webshare.md) | ❌ | ✅ | ❌ | ❌ | ❌ |

#### Other Parameters

| Provider | ASN | OS | IPv | Lifetime | IP Lock | Extra Params |
|---|---|---|---|---|---|---|
| [Decodo](decodo.md) | ✅ | ❌ | ❌ | ❌ | ❌ | 1 |
| [OxyLabs](oxylabs.md) | ❌ | ❌ | ❌ | ❌ | ❌ | 0 |
| [WebShare](webshare.md) | ❌ | ❌ | ❌ | ❌ | ❌ | 0 |

---

## Static Proxy Pools (`StaticProxyPool`)

9 providers also offer static proxy lists (dedicated or shared Datacenter, ISP, and Mobile IPs downloaded from the provider dashboard). Use [`StaticProxyPool`](../guides/static-pools.md) for thread-safe client-side rotation, consumption tracking, and dead-proxy quarantine:

| Provider | Static Pools | Usage in `prostor` |
|---|---|---|
| [Byteful](byteful.md) | Datacenter, ISP | `StaticProxyPool.from_file(...)` |
| [Decodo](decodo.md) | Datacenter, ISP | `StaticProxyPool.from_file(...)` |
| [Evomi](evomi.md) | ISP | `StaticProxyPool.from_file(...)` |
| [FloppyData](floppydata.md) | Datacenter, ISP | `StaticProxyPool.from_file(...)` |
| [IPRoyal](iproyal.md) | Datacenter, ISP, Mobile | `StaticProxyPool.from_file(...)` |
| [NodeMaven](nodemaven.md) | ISP | `StaticProxyPool.from_file(...)` |
| [OxyLabs](oxylabs.md) | ISP | `StaticProxyPool.from_file(...)` |
| [Proxy-Seller](proxyseller.md) | ISP, Mobile | `StaticProxyPool.from_file(...)` |
| [WebShare](webshare.md) | Datacenter, ISP | `StaticProxyPool.from_file(...)` |

```python
from prostor import RotationStrategy, StaticProxyPool

pool = StaticProxyPool.from_file("proxies.txt", strategy=RotationStrategy.ROUND_ROBIN)
proxy = pool.get_proxy()
```
