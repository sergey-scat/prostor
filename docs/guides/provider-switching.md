# Provider Switching & Strictness Policy

One of the primary design goals of `prostor` is allowing developers to swap proxy providers without modifying their application or scraping logic.

However, different providers support vastly different targeting features. For example, Decodo Residential supports operating system targeting, while WebShare Datacenter only supports country targeting.

To handle these discrepancies safely, `prostor` implements a two-tier strictness policy.

---

## Strict Mode vs. Lenient Mode

The behavior is controlled by the `strict` boolean parameter:

- **Configured globally**: `RotatingProxyProvider(..., strict=True)` (default is `True`).
- **Overridden per call**: `provider.get_proxy(..., strict=False)`.

| Behavior | Strict Mode (`strict=True`) | Lenient Mode (`strict=False`) |
|---|---|---|
| **Philosophy** | Fail-fast, zero silent targeting degradation. | Seamless fallback across different providers. |
| **Unsupported optional parameter** (`continent`, `state`, `city`, `zip_code`, `asn`, `os`, `ip_version`, or `extra_params` key) | Raises `UnsupportedParameterError`. | Emits `UnsupportedParameterWarning`, omits parameter from credentials. |
| **Unsupported or out-of-range `lifetime`** | Raises `UnsupportedParameterError`. | Emits `UnsupportedParameterWarning`, keeps default or supplied value. |
| **Constrained value violation** (e.g. state outside `allowed_countries` or value outside `allowed_values`) | Raises `UnsupportedParameterError`. | Emits `UnsupportedParameterWarning`, omits parameter (or falls back to default). |
| **Parameter relation violation** (missing `requires` dependency or active `incompatible_with` conflict) | Raises `UnsupportedParameterError`. | Emits `UnsupportedParameterWarning`, retains all user-supplied parameters as-is. |
| **Unsupported `sticky_range`** (pool uses `session_id` or lacks sticky support) | Raises `UnsupportedParameterError` at init. | Emits `UnsupportedParameterWarning` at init, ignores `sticky_range`. |
| **Unsupported fundamental parameter** (`protocol`, `sticky`, `country`) | **Always** raises `UnsupportedParameterError`. | **Always** raises `UnsupportedParameterError`. |

---

## Strict Mode in Action (Default)

In strict mode, attempting to use an unsupported parameter fails fast:

```python
from prostor import (
    ProxyPoolType,
    ProxyProviderName,
    RotatingProxyProvider,
    UnsupportedParameterError,
)

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.WEBSHARE,
    proxy_pool=ProxyPoolType.DATACENTER,  # Webshare datacenter only supports country
    username="user",
    password="pass",
    strict=True,
)

try:
    proxy = provider.get_proxy(country="US", city="Chicago")
except UnsupportedParameterError as err:
    print(f"Caught error: {err}")
    # Parameter 'city' is not supported by provider 'webshare' for pool 'datacenter'.
```

---

## Lenient Mode in Action

In lenient mode, optional parameters unsupported by the provider are gracefully omitted with a warning:

```python
import warnings
from prostor import UnsupportedParameterWarning

with warnings.catch_warnings(record=True) as captured:
    warnings.simplefilter("always")

    # City is unsupported by Webshare Datacenter, so it is ignored
    proxy = provider.get_proxy(country="US", city="Chicago", strict=False)

    print(proxy.url)
    # http://user-us-rotate:pass@p.webshare.io:80

    for w in captured:
        if issubclass(w.category, UnsupportedParameterWarning):
            print(f"Warning: {w.message}")
            # Parameter 'city' is not supported by provider 'webshare' for pool 'datacenter'. It will be ignored.
```

---

## Fundamental Parameters Exception

To prevent severe bugs (such as protocol incompatibility or unauthenticated sessions), the following parameters **always** raise `UnsupportedParameterError`, even when `strict=False`:

1. **`protocol`**: If the provider does not support the requested protocol (e.g., requesting HTTPS on WebShare).
2. **`sticky`**: If the provider pool does not support sticky sessions.
3. **`country`**: If the provider does not support country-level targeting.
