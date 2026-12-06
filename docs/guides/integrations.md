# Client Integrations Guide

`RotatingProxyProvider.get_proxy()` returns a `GeneratedProxy` (a subclass of [`ProxyServer`](https://github.com/sergey-scat/proxy-string) from [`proxy-string`](https://github.com/sergey-scat/proxy-string)), and `StaticProxyPool.get_proxy()` returns a [`ProxyServer`](https://github.com/sergey-scat/proxy-string).

This object adheres to WHATWG URL formatting and provides built-in `.prepare_for(...)` adapters for popular Python networking and browser automation libraries.

---

## 1. Requests

Using the `prepare_for("requests")` adapter returns a dictionary mapping schemes to proxy URLs:

```python
import requests
from prostor import ProxyPoolType, ProxyProviderName, RotatingProxyProvider

provider = RotatingProxyProvider(
    provider_name=ProxyProviderName.IPROYAL,
    proxy_pool=ProxyPoolType.RESIDENTIAL,
    username="user",
    password="password",
)

proxy = provider.get_proxy(country="US")

# proxy.prepare_for("requests") returns:
# {'http': 'http://user:password_country-us@geo.iproyal.com:12321',
#  'https': 'http://user:password_country-us@geo.iproyal.com:12321'}

response = requests.get(
    "https://httpbin.org/ip",
    proxies=proxy.prepare_for("requests"),
    timeout=10,
)
print(response.json())
```

---

## 2. HTTPX (Sync & Async)

HTTPX accepts proxy URLs directly via the `proxy` keyword:

=== "Synchronous"

    ```python
    import httpx

    with httpx.Client(proxy=proxy.url, timeout=10) as client:
        response = client.get("https://httpbin.org/ip")
        print(response.json())
    ```

=== "Asynchronous"

    ```python
    import httpx

    async with httpx.AsyncClient(proxy=proxy.url, timeout=10) as client:
        response = await client.get("https://httpbin.org/ip")
        print(response.json())
    ```

---

## 3. aiohttp

`aiohttp` accepts the proxy URL in request calls:

```python
import aiohttp

async def fetch():
    async with aiohttp.ClientSession() as session:
        async with session.get("https://httpbin.org/ip", proxy=proxy.url) as response:
            data = await response.json()
            print(data)
```

---

## 4. Playwright

Playwright requires proxy settings in a dictionary format (`server`, `username`, `password`), which `prepare_for("playwright")` provides automatically:

```python
from playwright.sync_api import sync_playwright

# proxy.prepare_for("playwright") returns:
# {'server': 'http://geo.iproyal.com:12321', 'username': 'user', 'password': 'password_country-us'}

with sync_playwright() as p:
    browser = p.chromium.launch(proxy=proxy.prepare_for("playwright"))
    page = browser.new_page()
    page.goto("https://httpbin.org/ip")
    print(page.content())
    browser.close()
```

---

## 5. Selenium

For Selenium WebDriver, configure Chrome options:

```python
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

options = Options()
# Pass gateway host and port
options.add_argument(f"--proxy-server={proxy.protocol}://{proxy.host}:{proxy.port}")

# Note: For proxies requiring credentials, use a browser extension or CDP auth
driver = webdriver.Chrome(options=options)
driver.get("https://httpbin.org/ip")
```

---

## 6. Safe Logging & Password Masking

To prevent sensitive credentials from leaking into log files or monitoring consoles, `ProxyServer.__repr__` (and `GeneratedProxy.__repr__`) masks passwords:

```python
# Prints: GeneratedProxy(host='geo.iproyal.com', port=12321, ..., password='***', ...)
print(repr(proxy))
```
