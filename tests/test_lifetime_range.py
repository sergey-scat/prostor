"""Tests for provider lifetime range validation in strict and lenient modes."""

from datetime import timedelta

import pytest
from prostor.builder import _format_duration
from prostor.enums import ProxyPoolType, ProxyProviderName
from prostor.exceptions import (
    UnsupportedParameterError,
    UnsupportedParameterWarning,
    ValidationError,
)
from prostor.provider import RotatingProxyProvider
from prostor.types import LifetimeInput

# ---------------------------------------------------------------------------
# Unit tests for _format_duration helper
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("duration", "expected"),
    [
        (timedelta(seconds=1), "1s"),
        (timedelta(seconds=10), "10s"),
        (timedelta(minutes=1), "1m"),
        (timedelta(minutes=45), "45m"),
        (timedelta(minutes=90), "90m"),
        (timedelta(minutes=120), "2h"),
        (timedelta(hours=24), "24h"),
        (timedelta(days=7), "7d"),
    ],
)
def test_format_duration_various_units_produces_readable_string(
    duration: timedelta, expected: str
) -> None:
    """Test _format_duration helper produces concise human-readable output."""
    assert _format_duration(duration) == expected


# ---------------------------------------------------------------------------
# Tests for default lifetime (lifetime=None)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("provider_name", "omitted_token"),
    [
        (ProxyProviderName.DATAIMPULSE, "sessttl"),
        (ProxyProviderName.BYTEFUL, "_ttl_"),
        (ProxyProviderName.DECODO, "sessionduration"),
        (ProxyProviderName.EVOMI, "lifetime"),
        (ProxyProviderName.FLOPPYDATA, "rotation-"),
        (ProxyProviderName.IPROYAL, "lifetime"),
        (ProxyProviderName.NODEMAVEN, "-ttl-"),
        (ProxyProviderName.OXYLABS, "sesstime"),
        (ProxyProviderName.PROXYSELLER, "_ttl_"),
        (ProxyProviderName.SOAX, "rotate-timed"),
    ],
)
def test_default_lifetime_omitted_does_not_trigger_range_error(
    provider_name: ProxyProviderName,
    omitted_token: str,
) -> None:
    """Test sticky session without explicit or default lifetime omits lifetime token."""
    provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    assert provider.lifetime is None
    proxy = provider.get_proxy(sticky=True)
    assert proxy is not None
    assert omitted_token not in str(proxy)


# ---------------------------------------------------------------------------
# Tests for all 8 supported providers with valid boundary values
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("provider_name", "min_val", "max_val"),
    [
        (ProxyProviderName.DATAIMPULSE, "1m", "120m"),
        (ProxyProviderName.BYTEFUL, "1m", "24h"),
        (ProxyProviderName.DECODO, "1m", "24h"),
        (ProxyProviderName.EVOMI, "1m", "24h"),
        (ProxyProviderName.FLOPPYDATA, "1m", "60m"),
        (ProxyProviderName.IPROYAL, "1s", "7d"),
        (ProxyProviderName.NODEMAVEN, "1m", "24h"),
        (ProxyProviderName.OXYLABS, "1m", "24h"),
        (ProxyProviderName.PROXYSELLER, "1s", "24h"),
        (ProxyProviderName.SOAX, "10s", "7d"),
    ],
)
def test_lifetime_boundary_values_succeed_in_strict_mode(
    provider_name: ProxyProviderName, min_val: str, max_val: str
) -> None:
    """Test exact min and max lifetime boundaries succeed without warnings or errors."""
    provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    proxy_min = provider.get_proxy(sticky=True, lifetime=min_val)
    proxy_max = provider.get_proxy(sticky=True, lifetime=max_val)

    assert proxy_min is not None
    assert proxy_max is not None


# ---------------------------------------------------------------------------
# Tests for out-of-range values in strict mode (must raise error)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("provider_name", "out_of_range_val"),
    [
        (ProxyProviderName.DATAIMPULSE, "121m"),
        (ProxyProviderName.BYTEFUL, "25h"),
        (ProxyProviderName.DECODO, "1441m"),
        (ProxyProviderName.EVOMI, "1441m"),
        (ProxyProviderName.FLOPPYDATA, "61m"),
        (ProxyProviderName.IPROYAL, "8d"),
        (ProxyProviderName.NODEMAVEN, "25h"),
        (ProxyProviderName.NODEMAVEN, "30s"),
        (ProxyProviderName.OXYLABS, "25h"),
        (ProxyProviderName.PROXYSELLER, "25h"),
        (ProxyProviderName.SOAX, "5s"),
        (ProxyProviderName.SOAX, "8d"),
    ],
)
def test_lifetime_out_of_range_strict_mode_raises_unsupported_parameter_error(
    provider_name: ProxyProviderName, out_of_range_val: str
) -> None:
    """Test out-of-range lifetime raises UnsupportedParameterError in strict mode."""
    provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    with pytest.raises(UnsupportedParameterError, match="out of supported range"):
        provider.get_proxy(sticky=True, lifetime=out_of_range_val)


def test_byteful_sub_minute_lifetime_rounds_up_to_one_minute_in_strict_mode() -> None:
    """Test Byteful (timedelta_to_dhm) rounds sub-minute durations up to 1m during range validation."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.BYTEFUL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    proxy = provider.get_proxy(sticky=True, lifetime="30s")
    assert "_ttl_1m:" in str(proxy)


def test_sub_second_timedelta_formats_duration_and_converts_without_zero() -> None:
    """Test sub-second positive timedelta rounds up cleanly in _format_duration and IPRoyal."""
    assert _format_duration(timedelta(milliseconds=500)) == "1s"
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    proxy = provider.get_proxy(sticky=True, lifetime=timedelta(milliseconds=500))
    assert "_lifetime-1s@" in str(proxy)
    assert "out of supported range" not in str(proxy)


# ---------------------------------------------------------------------------
# Tests for out-of-range values in non-strict mode (must warn and keep value)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("provider_name", "out_of_range_val", "expected_token_fragment"),
    [
        (ProxyProviderName.DATAIMPULSE, "150m", "sessttl.150"),
        (ProxyProviderName.BYTEFUL, "25h", "_ttl_25h"),
        (ProxyProviderName.DECODO, "1500m", "sessionduration-1500"),
        (ProxyProviderName.EVOMI, "1500m", "lifetime-1500"),
        (ProxyProviderName.FLOPPYDATA, "61m", "rotation-61"),
        (ProxyProviderName.IPROYAL, "8d", "lifetime-192h"),
        (ProxyProviderName.NODEMAVEN, "25h", "ttl-25h"),
        (ProxyProviderName.OXYLABS, "25h", "sesstime-1500"),
        (ProxyProviderName.PROXYSELLER, "25h", "_ttl_25h"),
        (ProxyProviderName.SOAX, "5s", "rotate-timed_5"),
    ],
)
def test_lifetime_out_of_range_lenient_mode_warns_and_retains_value(
    provider_name: ProxyProviderName,
    out_of_range_val: str,
    expected_token_fragment: str,
) -> None:
    """Test out-of-range lifetime emits warning and preserves value in lenient mode."""
    provider = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(UnsupportedParameterWarning, match="out of supported range"):
        proxy = provider.get_proxy(sticky=True, lifetime=out_of_range_val)

    assert expected_token_fragment in str(proxy)


# ---------------------------------------------------------------------------
# Tests for providers that do not support lifetime at all
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "provider_name",
    [
        ProxyProviderName.PACKETSTREAM,
        ProxyProviderName.WEBSHARE,
    ],
)
def test_unsupported_lifetime_provider_strict_raises_vs_lenient_warns(
    provider_name: ProxyProviderName,
) -> None:
    """Test providers without lifetime support fail in strict and warn in lenient."""
    provider_strict = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError, match="Parameter 'lifetime' is not supported"
    ):
        provider_strict.get_proxy(sticky=True, lifetime=60)

    provider_lenient = RotatingProxyProvider(
        provider_name=provider_name,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        strict=False,
    )
    with pytest.warns(
        UnsupportedParameterWarning, match="Parameter 'lifetime' is not supported"
    ):
        proxy = provider_lenient.get_proxy(sticky=True, lifetime=60)
    assert proxy is not None


# ---------------------------------------------------------------------------
# Tests for default_lifetime parameter on RotatingProxyProvider
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lifetime_input", "expected_td"),
    [
        (None, None),
        (30, timedelta(minutes=30)),
        ("2h", timedelta(hours=2)),
        ("45s", timedelta(seconds=45)),
        (timedelta(minutes=90), timedelta(minutes=90)),
    ],
)
def test_init_lifetime_valid_inputs_normalized_to_timedelta(
    lifetime_input: LifetimeInput | None,
    expected_td: timedelta | None,
) -> None:
    """Test RotatingProxyProvider normalizes valid lifetime inputs to timedelta."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        lifetime=lifetime_input,
    )
    assert provider.lifetime == expected_td


@pytest.mark.parametrize("invalid_lifetime", [0, -15, "abc", "0m", True])
def test_init_lifetime_invalid_input_raises_validation_error(
    invalid_lifetime: object,
) -> None:
    """Test invalid lifetime raises ValidationError on initialization."""
    with pytest.raises(ValidationError, match=r"Lifetime|lifetime"):
        RotatingProxyProvider(
            provider_name=ProxyProviderName.IPROYAL,
            proxy_pool=ProxyPoolType.RESIDENTIAL,
            username="user1",
            password="passw1",
            lifetime=invalid_lifetime,  # type: ignore[arg-type]
        )


def test_default_lifetime_applied_to_sticky_and_overridden_per_call() -> None:
    """Test default lifetime applies to sticky requests, skips rotating, and allows per-call override."""
    provider = RotatingProxyProvider(
        provider_name=ProxyProviderName.IPROYAL,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        lifetime=45,
    )

    # Rotating proxy must not include lifetime
    rotating_proxy = provider.get_proxy(sticky=False, country="US")
    assert "lifetime" not in str(rotating_proxy)

    # Sticky proxy without lifetime uses default lifetime
    sticky_default = provider.get_proxy(sticky=True, country="US")
    assert "_lifetime-45m@" in str(sticky_default)

    # get_sticky without lifetime uses default lifetime
    sticky_helper = provider.get_sticky(country="US")
    assert "_lifetime-45m@" in str(sticky_helper)

    # Explicit per-call lifetime overrides default lifetime
    sticky_override = provider.get_proxy(sticky=True, lifetime="2h", country="US")
    assert "_lifetime-2h@" in str(sticky_override)
    assert "45m" not in str(sticky_override)


def test_default_lifetime_respects_range_and_unsupported_strict_vs_lenient() -> None:
    """Test default lifetime obeys range limits, unsupported providers, and ip_lock rules."""
    # Out-of-range lifetime fails in strict mode, warns in lenient override
    dataimpulse = RotatingProxyProvider(
        provider_name=ProxyProviderName.DATAIMPULSE,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        lifetime=180,  # DataImpulse max is 120m
        strict=True,
    )
    with pytest.raises(UnsupportedParameterError, match="out of supported range"):
        dataimpulse.get_proxy(sticky=True)

    with pytest.warns(UnsupportedParameterWarning, match="out of supported range"):
        proxy_lenient = dataimpulse.get_proxy(sticky=True, strict=False)
    assert "sessttl.180:" in str(proxy_lenient)

    # Unsupported lifetime provider (PacketStream) ignores lifetime in rotating mode,
    # raises in strict sticky mode, and warns/omits in lenient sticky mode
    packetstream = RotatingProxyProvider(
        provider_name=ProxyProviderName.PACKETSTREAM,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        lifetime=30,
        strict=True,
    )
    assert "lifetime" not in str(packetstream.get_proxy(sticky=False))

    with pytest.raises(
        UnsupportedParameterError, match="Parameter 'lifetime' is not supported"
    ):
        packetstream.get_sticky()

    with pytest.warns(
        UnsupportedParameterWarning, match="Parameter 'lifetime' is not supported"
    ):
        ps_lenient = packetstream.get_sticky(strict=False)
    assert "lifetime" not in str(ps_lenient)

    # ip_lock conflict with default lifetime on Evomi (incompatible_with: [ip_lock])
    evomi = RotatingProxyProvider(
        provider_name=ProxyProviderName.EVOMI,
        proxy_pool=ProxyPoolType.RESIDENTIAL,
        username="user1",
        password="passw1",
        lifetime=30,
        strict=True,
    )
    with pytest.raises(
        UnsupportedParameterError,
        match="Parameters 'lifetime' and 'ip_lock' cannot be used together",
    ):
        evomi.get_proxy(sticky=True, ip_lock=True)

    with pytest.warns(
        UnsupportedParameterWarning,
        match="Parameters 'lifetime' and 'ip_lock' cannot be used together",
    ):
        evomi_lenient = evomi.get_proxy(sticky=True, ip_lock=True, strict=False)
    assert "lockedsession-" in str(evomi_lenient)
    assert "lifetime-30" in str(evomi_lenient)
