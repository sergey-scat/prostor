# Custom Providers & Declarative YAML

`prostor` uses a declarative YAML-based configuration engine. You can add new proxy providers or override existing configurations without changing Python code.

---

## 1. Writing a Provider Specification

Create a YAML file (e.g. `custom_proxy.yaml`):

```yaml
name: my_custom_provider
supported_protocols: [http, https, socks5]

common:
  hosts:
    default: proxy.custom.com
  ports:
    default: 8080
    socks5: 1080
  auth_format:
    target: username
    separator: "-"
    default_style: kv
    kv_separator: "-"
    param_order:
      - user
      - country
      - session
    main_params:
      user:
        style: value_only
        converters:
          - raw
      country:
        style: kv
        key: country
        converters:
          - get_attr_alpha_2
          - lowercase
      session:
        style: kv
        key: session
        converters:
          - raw
    extra_params:
      fast:
        style: key_only
        key: fast
        description: "Optional provider flag serialized as a bare key when truthy."
      udp:
        style: key_only
        key: udp
        requires: [sticky, protocol:socks5]
        description: "Requires sticky=True and SOCKS5 protocol."
      rotate_requests:
        style: kv
        key: rotate_requests
        requires: [sticky]
        incompatible_with: [lifetime]
        converters: [raw]
  rotation:
    sticky:
      strategy: session_id
      param_name: session
      id_length: 8

pools:
  residential:
    supported_main_params: [country]
    supported_extra_params: [fast, udp, rotate_requests]
```

---

## 2. Loading the Custom Specification

Pass the path to your YAML file via `RotatingProxyProvider.from_config(...)` (custom configs must define a unique `name` that does not conflict with built-in `ProxyProviderName` values):

```python
from pathlib import Path
from prostor import ProxyPoolType, RotatingProxyProvider

provider = RotatingProxyProvider.from_config(
    Path("custom_proxy.yaml"),
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="my_user",
    password="my_pass",
)

print(provider.is_custom_provider)  # True
print(provider.provider_name)  # "my_custom_provider"

proxy = provider.get_proxy(country="DE", sticky=True)
print(proxy.url)
# http://my_user-country-de-session-1a2b3c4d:my_pass@proxy.custom.com:8080
```

Parsed YAML specifications are cached in memory by canonical file path. If you update a custom YAML file at runtime, pass `reload=True` to `RotatingProxyProvider.from_config(...)` or call `prostor.clear_config_cache()` to reset the cache.

---

## 3. Pool Inheritance & Deep Merge (`extends`)

To keep configuration files DRY, pools support inheritance and deep merging:

- **Resolution Hierarchy**: `common` → `ancestor_pool` (via `extends`) → `target_pool`.
- **Network Mapping (`hosts` & `ports`)**: Protocol-to-host (`hosts: {default: ..., http: ..., https: ..., socks5: ...}`) and protocol-to-port (`ports: {default: ...}`) dictionaries are inherited and merged (`{**base, **child}`).
- **Separators & Parameter Styles**: `auth_format` supports `base_separator` (e.g. `__` between the base username/password and parameter tokens, as in DataImpulse), `separator` between tokens, `default_style` (`kv`, `value_only`, `key_only`), and `kv_separator` (overridable per parameter rule).
- **Granular Parameter Overrides & Constraints**: When specifying `auth_format.main_params` or `auth_format.extra_params`, parameter rules are deeply merged attribute-by-attribute. You can override or clear (`[]`) individual fields (`default`, `converters`, `allowed_countries`, `allowed_values`, `min_lifetime`, `max_lifetime`, `requires`, `incompatible_with`) without repeating unchanged properties.
- **Parameter Dependencies & Exclusions (`requires` / `incompatible_with`)**: Any rule in `main_params` or `extra_params` can declare `requires: [...]` (all targets must be active) and `incompatible_with: [...]` (none of the targets may be active concurrently). Targets can reference any parameter name declared in `auth_format` or system context tokens (`sticky`, `ip_lock`, `protocol:http`, `protocol:https`, `protocol:socks5`). Child pools inherit relations from `common`/`extends` and can clear them with `[]`. Invalid targets, self-references, contradictions, and `requires` cycles raise `ConfigurationError` on pool resolution.
- **Rotation, Sticky Strategies & IP Lock**: `rotation` configures optional `rotation_flag: true` (for rotating mode) and `sticky` with `strategy: session_id` (`param_name`, `id_length`), `numeric_session_id` (`min_session_id`, `max_session_id`), or `port_range` (`min_port`, `max_port`), plus optional `ip_lock` (`session_key: <alt_key>` or `iplock_flag: true`).
- **Credential & Flag Tokens in `param_order`**: Base credentials (`user` or `passw`), `rotation_flag`, and `iplock_flag` are declared as regular parameters in `main_params` and positioned explicitly via `param_order`. Flags with `style: key_only` emit just their `key` without delimiters when active.
- **`extends` keyword**: A pool can inherit all settings from another pool in the same provider. Child pools can also clear inherited `supported_main_params` / `supported_extra_params` with `[]`.

### Example: Eliminating Duplication with `extends`

```yaml
name: advanced_provider
supported_protocols: [http, https, socks5]

common:
  hosts:
    default: gate.example.com
  ports:
    default: 7000
  auth_format:
    target: username
    separator: "-"
    default_style: kv
    kv_separator: "-"
    param_order: [user, country, state, city]
    main_params:
      user:
        style: kv
        key: user
        converters: [raw]
      country:
        converters: [get_attr_alpha_2, lowercase]
      city:
        converters: [underscore, lowercase]
      state:
        converters: [get_attr_name, underscore, lowercase, add_us_prefix]
        allowed_countries: [us]
  rotation:
    sticky:
      strategy: session_id

pools:
  residential:
    supported_main_params: [country, state, city]

  # ISP pool overrides host, default port, port-range sticky rotation, and state converters
  isp:
    hosts:
      default: isp.example.com
    ports:
      default: 10000
    auth_format:
      main_params:
        state:
          converters: [get_attr_name, underscore, lowercase]
          allowed_countries: [us]
    rotation:
      sticky:
        strategy: port_range
        min_port: 10001
        max_port: 63000
    supported_main_params: [country, state, city]

  # Datacenter inherits everything from ISP, overriding only the host!
  datacenter:
    extends: isp
    hosts:
      default: dc.example.com
```

---

## 4. Built-in Composable Converters

Converters transform input Python values into provider-formatted strings:

### Attribute Extractors
- `get_attr_alpha_2`: Extracts ISO 3166-1 two-letter country code (`"US"`).
- `get_attr_alpha_3`: Extracts ISO 3166-1 three-letter country code (`"USA"`).
- `get_attr_name`: Extracts official country or subdivision name.
- `get_attr_code`: Extracts subdivision code (e.g. `"US-NY"`).
- `get_subdivision_short_code`: Extracts short subdivision code (`"NY"`).

### Text Transformers
- `lowercase`: Converts string to lower case (`"US"` → `"us"`).
- `uppercase`: Converts string to upper case (`"us"` → `"US"`).
- `titlecase`: Converts string to title case (`"new york"` → `"New York"`).
- `underscore`: Replaces spaces and hyphens with underscores (`"New York"` → `"New_York"`).
- `letters_underscore`: Transliterates diacritics to ASCII via NFKD, replaces spaces and hyphens with underscores, and strips remaining non-ASCII-letter characters (`"São Paulo"` → `"Sao_Paulo"`, `"St. Louis"` → `"St_Louis"`).
- `compact`: Removes spaces, hyphens, and underscores (`"New York"` → `"newyork"`).
- `dot`: Replaces spaces, hyphens, and underscores with dots (`"New York"` → `"New.York"`).
- `hyphen`: Replaces spaces and underscores with hyphens (`"New York"` → `"New-York"`).
- `add_us_prefix`: Prepends `us_` idempotently.
- `add_as_prefix`: Prepends `AS` idempotently (`15169` → `"AS15169"`).
- `os_to_evomi_device`: Maps `OSType` to Evomi device strings (`windows`, `apple`, `unix`).
- `continent_to_name`: Maps continent code to full English continent name (`"na"` → `"North America"`).
- `continent_to_iproyal_region`: Maps continent code (`af`, `eu`, `na`, `sa`) to IPRoyal region wire values (`"northamerica"`, etc.).
- `iproyal_us_city_suffix`: Context-aware converter that idempotently appends `" City"` when `country` is `"US"` and the city matches one of the 8 US state-homonymous cities (`California`, `Delaware`, `Kansas`, `New York`, `Oklahoma`, `Oregon`, `Washington`, `Wyoming`).
- `ip_version_to_nodemaven_ipv4`: Maps IPv4 (`4` / `"ipv4"`) to NodeMaven's `"true"` flag value.

### Duration & Unit Formatters
- `raw`: Passes the value as string.
- `timedelta_to_dhm`: Formats duration into optimal `d`, `h`, or `m` unit, rounding sub-minute values up (`1d`, `2h`, `30m`).
- `timedelta_to_hms`: Formats duration into optimal single `h`, `m`, or `s` unit (`24h`, `90m`, `45s`).
- `timedelta_to_minutes`: Formats duration as integer minutes (`60`).
- `timedelta_to_seconds`: Formats duration as integer seconds (`3600`).
- `timedelta_to_composite_hms`: Composite formatting for services like NodeMaven (`8m20s`, `1h30m`).

---

## 5. Registering Custom Converters

You can register custom converter functions in Python:

```python
from prostor import register_converter

# Using decorator syntax:
@register_converter("clean_city_hyphen")
def clean_city_hyphen(val: object) -> str:
    return str(val).strip().replace(" ", "-").lower()

# Or direct function registration:
register_converter("hex_hash", lambda val: hex(hash(val)))
```

Converter registration (`register_converter` and `unregister_converter`) is thread-safe and raises `ConfigurationError` on invalid names, duplicates (when `overwrite=False`), unknown converters, or attempts to unregister built-in converters.
