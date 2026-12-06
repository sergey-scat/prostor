# Static Proxy Pools Guide

While `RotatingProxyProvider` generates connection strings for dynamic rotating gateways, `StaticProxyPool` manages rotation, consumption, and health tracking for static proxy lists in memory. Duplicate proxies are automatically deduplicated while preserving insertion order.

---

## When to Use `StaticProxyPool`

Use `StaticProxyPool` when:

- You download a fixed list of datacenter or ISP proxies (IP:port:user:pass) from a dashboard.
- You need client-side round-robin or random rotation.
- You need thread-safe proxy dispensing in multi-threaded scrapers.
- You want to temporarily quarantine failed or banned proxies and re-enable them individually or all at once.

---

## Initializing a Pool

### From a Text File (`from_file`)

```python
from prostor import RotationStrategy, StaticProxyPool

# Read proxies from a text file
pool = StaticProxyPool.from_file(
    "proxies.txt",
    strategy=RotationStrategy.ROUND_ROBIN,  # or "round_robin", "random"
    loop=True,                             # Wrap around when reaching the end
    consume=False,                         # Don't delete proxies after retrieval
    protocol="http",                       # Default protocol if missing ("http", "https", "socks5", "socks4")
)
```

The file parser automatically skips:
- Empty lines and whitespace
- Comment lines starting with `#`

### From Python Strings or Objects (`StaticProxyPool`)

`StaticProxyPool(...)` accepts any iterable of [`ProxyServer`](https://github.com/sergey-scat/proxy-string) objects, proxy strings (skipping blank lines and `#` comments), or a mix of both, along with optional `protocol`, `string_format`, and `ignore_invalid` parameters:

```python
pool = StaticProxyPool(
    [
        "http://user1:pass1@1.2.3.4:8080",
        "http://user2:pass2@5.6.7.8:8080",
        "socks5://user3:pass3@9.10.11.12:1080",
    ],
    strategy=RotationStrategy.RANDOM,
    ignore_invalid=False,
)
```

> [!NOTE]
> Both `StaticProxyPool(...)` and `StaticProxyPool.from_file()` validate `strategy` and `protocol` up front and raise `ValidationError` on malformed proxy rows when `ignore_invalid=False` (default).

---

## Rotation Strategies

### Round-Robin (`RotationStrategy.ROUND_ROBIN`)

Dispenses proxies sequentially in circular order:

```python
proxy1 = pool.get_proxy()
proxy2 = pool.get_proxy()
```

### Random (`RotationStrategy.RANDOM`)

- With `loop=True` (default): selects proxies uniformly at random with replacement.
- With `loop=False` (and `consume=False`): shuffles the pool on initialization and `reset()`, serving each active proxy once without replacement before raising `PoolExhaustedError`.

---

## Exhaustion & Consumption Control

### Looping (`loop`)

- **`loop=True` (default)**: Rotation continues indefinitely (wrapping around in round-robin mode, or sampling with replacement in random mode).
- **`loop=False`**: Once every active proxy has been served, `pool.is_exhausted` becomes `True` and calling `get_proxy()` raises `PoolExhaustedError`:

```python
from prostor import PoolExhaustedError

while not pool.is_exhausted:
    proxy = pool.get_proxy()

try:
    proxy = pool.get_proxy()
except PoolExhaustedError:
    print("All proxies in the pool have been served.")
```

### Consumption Mode (`consume`)

- **`consume=False` (default)**: Proxies remain in the pool and are served repeatedly (or once when `loop=False`).
- **`consume=True`**: Each call to `get_proxy()` pops the proxy from the active pool. Once empty, `pool.is_exhausted` is `True` and `PoolExhaustedError` is raised. In Round-Robin mode, consumption operates in $O(1)$ FIFO order backed by an internal double-ended queue (`collections.deque`).

---

## Quarantine & Health Tracking

When a proxy fails (e.g. rate-limited, blocked, or timed out), quarantine it so it is skipped during rotation (`mark_dead()` also records already-consumed pool proxies when `consume=True`):

```python
proxy = pool.get_proxy()

try:
    response = requests.get("https://example.com", proxies=proxy.prepare_for("requests"))
    response.raise_for_status()
except Exception:
    # Mark proxy as dead to remove it from active rotation
    pool.mark_dead(proxy)
```

### Inspecting Pool Metrics

```python
print(f"Active proxies: {pool.active_count}")
print(f"Dead proxies:   {pool.dead_count} -> {pool.dead_proxies}")
print(f"Total proxies:  {pool.total_count}")
print(f"Exhausted:      {pool.is_exhausted}")
```

### Restoring Quarantined Proxies (`mark_alive` & `reset`)

To revive a single quarantined proxy back into active rotation:

```python
pool.mark_alive(proxy)
```

To revive all quarantined proxies back into the active rotation (and reset the cursor):

```python
pool.reset()
print(f"Active proxies after reset: {pool.active_count}")
```

---

## Thread Safety

`StaticProxyPool` uses `threading.RLock` internally. Methods like `get_proxy()`, `mark_dead()`, `mark_alive()`, `reset()`, and property accesses are safe for concurrent multi-threaded environments.
