# Installation

`prostor` requires **Python 3.12 or newer**. It uses zero network I/O during string generation and has minimal, high-performance dependencies (`attrs`, `cattrs`, [`proxy-string`](https://github.com/sergey-scat/proxy-string), `pycountry`, `pyyaml`).

---

## Using `uv` (Recommended)

[uv](https://github.com/astral-sh/uv) is an extremely fast Python package manager. To add `prostor` to your project:

```bash
uv add prostor
```

To install optional documentation dependencies:

```bash
uv sync --group docs
```

---

## Using `pip`

You can install `prostor` using standard `pip`:

```bash
pip install prostor
```

---

## Verifying Installation

Verify that `prostor` is properly installed by checking its version:

```python
import prostor

print(prostor.__version__)
```
