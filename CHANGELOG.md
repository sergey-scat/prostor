# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-04

### Added
- **Unified Rotating Proxy Engine (`RotatingProxyProvider`)**: Declarative YAML-driven adapter for generating rotating and sticky proxy connection strings (`ProxyServer` via `proxy-string`) across providers with zero code changes when switching.
- **11 Built-in Providers**: Byteful, DataImpulse, Decodo, Evomi, IPRoyal, NodeMaven, OxyLabs, PacketStream, Proxy-Seller, SOAX, and WebShare.
- **Proxy Pools & Protocols**: Support for Residential, Mobile, Datacenter, and ISP pools across HTTP, HTTPS, and SOCKS5 protocols.
- **Geographic, Network & Device Targeting**:
  - ISO 3166 validation and normalization (`country`, `state`, `city`, `zip_code`) powered by `pycountry`.
  - ASN, OS fingerprint (`os`), IP version (`ip_version`), and provider-specific `extra_params` (with `requires` / `incompatible_with` relation rules).
- **Sticky Sessions & Strict IP Lock**:
  - Support for session ID generation, numeric session ID ranges, and dynamic gateway port ranges (`sticky_range`).
  - Flexible `lifetime` inputs (integer minutes, duration strings like `"30s"`, `"10m"`, `"2h"`, `"1d"`, or `datetime.timedelta`).
  - `ip_lock=True` support to prevent silent exit-node rotation on supported providers.
- **Validation Modes (`strict=True` / `strict=False`)**: Fail-fast `UnsupportedParameterError` by default, with lenient fallback (`UnsupportedParameterWarning`) for seamless provider switching.
- **Static Proxy Pool Management (`StaticProxyPool`)**: Thread-safe (`threading.RLock`) in-memory rotation (`round_robin` / `random`), consumption mode (`consume=True`), looping control, and dead proxy quarantine (`mark_dead` / `reset`).
- **Extensibility**: Custom YAML configurations via `RotatingProxyProvider.from_config()`, pool inheritance (`extends`), and custom converter registration (`register_converter`).
- **Documentation & CI**: Full MkDocs Material documentation, 100% test coverage (`pytest`), `ruff` formatting/linting, `ty` static type checking, and automated PyPI publishing workflow.
