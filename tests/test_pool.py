"""Tests for StaticProxyPool, rotation strategies, thread safety, and lifecycle management."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import pytest_mock
from prostor import (
    PoolExhaustedError,
    ProxyPoolProtocol,
    RotationStrategy,
    StaticProxyPool,
    ValidationError,
)
from proxy_string import ProxyServer, ProxyServerProtocol, ProxyStringFormat


@pytest.fixture
def sample_proxies() -> list[ProxyServer]:
    """Provide a list of three distinct sample ProxyServer instances."""
    return [
        ProxyServer(
            protocol=ProxyServerProtocol.HTTP,
            host="192.168.1.1",
            port=8080,
            username="user1",
            password="pass1",
        ),
        ProxyServer(
            protocol=ProxyServerProtocol.HTTP,
            host="192.168.1.2",
            port=8080,
            username="user2",
            password="pass2",
        ),
        ProxyServer(
            protocol=ProxyServerProtocol.HTTP,
            host="192.168.1.3",
            port=8080,
            username="user3",
            password="pass3",
        ),
    ]


@pytest.fixture
def sample_strings() -> list[str]:
    """Provide a list of proxy strings."""
    return [
        "http://user1:pass1@192.168.1.1:8080",
        "http://user2:pass2@192.168.1.2:8080",
        "http://user3:pass3@192.168.1.3:8080",
    ]


def test_init_with_valid_proxy_servers_initializes_pool(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test initializing pool directly with ProxyServer objects."""
    pool = StaticProxyPool(sample_proxies)
    assert pool.total_count == 3
    assert pool.active_count == 3
    assert pool.dead_count == 0
    assert pool.dead_proxies == ()
    assert pool.strategy == RotationStrategy.ROUND_ROBIN
    assert pool.loop is True
    assert pool.consume is False
    assert pool.is_exhausted is False


def test_init_with_valid_strings_initializes_pool(sample_strings: list[str]) -> None:
    """Test initializing pool directly with string proxy representations."""
    pool = StaticProxyPool(sample_strings)
    assert pool.total_count == 3
    assert pool.active_count == 3
    assert pool.dead_count == 0


def test_init_with_mixed_inputs_and_protocol_override_normalizes_pool(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test initializing pool with mixed ProxyServer/str items and protocol override."""
    mixed = [sample_proxies[0], "192.168.1.2:8080:user2:pass2"]
    pool = StaticProxyPool(mixed, protocol="socks5")
    assert pool.total_count == 2
    assert all(p.protocol == ProxyServerProtocol.SOCKS5 for p in pool)


def test_init_deduplicates_proxies_preserving_order(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test duplicate proxies are deduplicated while preserving insertion order."""
    pool = StaticProxyPool(
        [
            sample_proxies[0],
            "http://user1:pass1@192.168.1.1:8080",
            sample_proxies[1],
            sample_proxies[0],
        ]
    )
    assert pool.total_count == 2
    assert list(pool) == [sample_proxies[0], sample_proxies[1]]


def test_init_with_bare_string_raises_validation_error() -> None:
    """Test passing a single bare string instead of an iterable raises ValidationError."""
    with pytest.raises(ValidationError, match="not a single string"):
        StaticProxyPool("http://user:pass@1.1.1.1:8080")


def test_init_with_empty_iterable_raises_validation_error() -> None:
    """Test that initializing with an empty list raises ValidationError."""
    with pytest.raises(
        ValidationError, match="cannot be initialized with an empty proxy list"
    ):
        StaticProxyPool([])


def test_init_with_only_comments_or_empty_lines_raises_validation_error() -> None:
    """Test initializing with lines containing only comments or whitespace raises ValidationError."""
    with pytest.raises(
        ValidationError, match="cannot be initialized with an empty proxy list"
    ):
        StaticProxyPool(["# comment", "   ", "\n"])


def test_init_with_invalid_string_raises_validation_error() -> None:
    """Test initializing with unparseable string raises ValidationError."""
    with pytest.raises(ValidationError, match="Failed to parse proxy string"):
        StaticProxyPool(["not-a-valid-proxy-string-at-all"])


def test_init_with_ignore_invalid_skips_bad_rows_and_respects_string_format() -> None:
    """Test ignore_invalid=True skips malformed string rows and applies string_format."""
    rows = [
        "# comment",
        "1.1.1.1:8080:12345:67890",
        "invalid_proxy_format",
        "2.2.2.2:8080:user2:pass2",
    ]
    pool = StaticProxyPool(
        rows,
        protocol=ProxyServerProtocol.SOCKS5,
        string_format=ProxyStringFormat.HOST_PORT_USER_PASS,
        ignore_invalid=True,
    )
    assert pool.total_count == 2
    assert pool.get_proxy().protocol == ProxyServerProtocol.SOCKS5


def test_init_with_unsupported_item_type_raises_validation_error() -> None:
    """Test initializing with unsupported type raises ValidationError even if ignore_invalid=True."""
    with pytest.raises(ValidationError, match="Expected ProxyServer or str"):
        StaticProxyPool([123], ignore_invalid=True)  # type: ignore[list-item]


def test_init_with_invalid_strategy_or_protocol_raises_validation_error(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test passing invalid strategy or protocol raises ValidationError."""
    with pytest.raises(ValidationError, match="Unknown rotation strategy"):
        StaticProxyPool(sample_proxies, strategy="unsupported_strategy")  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="Invalid protocol"):
        StaticProxyPool(sample_proxies, protocol="ftp")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("strategy_input", "expected_strategy"),
    [
        (RotationStrategy.ROUND_ROBIN, RotationStrategy.ROUND_ROBIN),
        ("round_robin", RotationStrategy.ROUND_ROBIN),
        (RotationStrategy.RANDOM, RotationStrategy.RANDOM),
        ("random", RotationStrategy.RANDOM),
    ],
)
def test_init_with_different_strategies_normalizes_correctly(
    sample_proxies: list[ProxyServer],
    strategy_input: str | RotationStrategy,
    expected_strategy: RotationStrategy,
) -> None:
    """Test strategy inputs are correctly normalized to RotationStrategy enum."""
    pool = StaticProxyPool(sample_proxies, strategy=strategy_input)  # type: ignore[arg-type]
    assert pool.strategy == expected_strategy


def test_from_file_with_valid_file_creates_pool(
    tmp_path: Path, sample_strings: list[str]
) -> None:
    """Test reading proxy pool from a valid text file."""
    proxy_file = tmp_path / "proxies.txt"
    content = "# Proxies list\n" + "\n".join(sample_strings) + "\n\n# End\n"
    proxy_file.write_text(content, encoding="utf-8")

    pool = StaticProxyPool.from_file(proxy_file, protocol=ProxyServerProtocol.HTTP)
    assert pool.total_count == 3
    assert pool.active_count == 3


def test_from_file_validates_strategy_and_protocol_before_reading_file(
    tmp_path: Path,
) -> None:
    """Test from_file rejects invalid strategy/protocol even before checking file existence."""
    missing_file = tmp_path / "does_not_exist.txt"

    with pytest.raises(ValidationError, match="Unknown rotation strategy"):
        StaticProxyPool.from_file(missing_file, strategy="bad")  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="Invalid protocol"):
        StaticProxyPool.from_file(missing_file, protocol="ftp")  # type: ignore[arg-type]


def test_from_file_with_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    """Test reading from non-existent file raises FileNotFoundError."""
    missing_file = tmp_path / "does_not_exist.txt"
    with pytest.raises(FileNotFoundError):
        StaticProxyPool.from_file(missing_file)


def test_from_file_with_invalid_line_raises_validation_error(tmp_path: Path) -> None:
    """Test from_file wraps malformed proxy line errors into ValidationError."""
    proxy_file = tmp_path / "proxies.txt"
    proxy_file.write_text("bad_row\n", encoding="utf-8")

    with pytest.raises(ValidationError, match="Failed to parse proxies from file"):
        StaticProxyPool.from_file(proxy_file, ignore_invalid=False)


def test_from_file_with_unicode_decode_error_propagates_unicode_error(
    tmp_path: Path,
) -> None:
    """Test from_file does not swallow UnicodeDecodeError as ValidationError."""
    proxy_file = tmp_path / "bad_encoding.txt"
    proxy_file.write_bytes(b"\xff\xfe\x00\x00")

    with pytest.raises(UnicodeDecodeError):
        StaticProxyPool.from_file(proxy_file, encoding="utf-8")


def test_from_file_with_ignore_invalid_skips_corrupted_lines(tmp_path: Path) -> None:
    """Test from_file ignores invalid rows when ignore_invalid is set to True."""
    proxy_file = tmp_path / "proxies.txt"
    proxy_file.write_text(
        "http://user:pass@1.1.1.1:8080\nbad_row\nhttp://user2:pass2@2.2.2.2:8080\n",
        encoding="utf-8",
    )

    pool = StaticProxyPool.from_file(proxy_file, ignore_invalid=True)
    assert pool.total_count == 2


def test_get_proxy_round_robin_with_loop_cycles_infinitely(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test round-robin strategy sequentially cycles through proxies and loops."""
    pool = StaticProxyPool(
        sample_proxies, strategy=RotationStrategy.ROUND_ROBIN, loop=True
    )

    results = [pool.get_proxy() for _ in range(7)]
    expected = [
        sample_proxies[0],
        sample_proxies[1],
        sample_proxies[2],
        sample_proxies[0],
        sample_proxies[1],
        sample_proxies[2],
        sample_proxies[0],
    ]
    assert results == expected
    assert pool.is_exhausted is False


def test_get_proxy_round_robin_without_loop_raises_pool_exhausted_error(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test round-robin without loop raises PoolExhaustedError once all proxies are served."""
    pool = StaticProxyPool(
        sample_proxies, strategy=RotationStrategy.ROUND_ROBIN, loop=False
    )

    assert pool.is_exhausted is False
    assert pool.get_proxy() == sample_proxies[0]
    assert pool.get_proxy() == sample_proxies[1]
    assert pool.get_proxy() == sample_proxies[2]
    assert pool.is_exhausted is True

    with pytest.raises(PoolExhaustedError, match="all proxies have been returned"):
        pool.get_proxy()


def test_get_proxy_random_strategy_with_loop_returns_proxies_from_pool(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test random strategy with loop=True returns members from active pool repeatedly."""
    pool = StaticProxyPool(sample_proxies, strategy=RotationStrategy.RANDOM, loop=True)

    returned = {pool.get_proxy() for _ in range(30)}
    assert returned == set(sample_proxies)
    assert pool.is_exhausted is False


def test_get_proxy_random_without_loop_serves_each_once_then_exhausts(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test random strategy with loop=False serves every active proxy once without replacement."""
    pool = StaticProxyPool(sample_proxies, strategy=RotationStrategy.RANDOM, loop=False)

    served = [pool.get_proxy() for _ in range(3)]
    assert len(served) == 3
    assert set(served) == set(sample_proxies)
    assert pool.is_exhausted is True

    with pytest.raises(PoolExhaustedError, match="all proxies have been returned"):
        pool.get_proxy()

    pool.reset()
    assert pool.is_exhausted is False
    served_after_reset = [pool.get_proxy() for _ in range(3)]
    assert set(served_after_reset) == set(sample_proxies)


def test_get_proxy_round_robin_with_consume_removes_proxies_until_exhausted(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test consume=True removes each proxy as it is retrieved in round-robin mode."""
    pool = StaticProxyPool(sample_proxies, consume=True)

    assert pool.active_count == 3
    assert pool.is_exhausted is False
    assert pool.get_proxy() == sample_proxies[0]
    assert pool.get_proxy() == sample_proxies[1]
    assert pool.get_proxy() == sample_proxies[2]
    assert pool.active_count == 0
    assert pool.is_exhausted is True

    with pytest.raises(PoolExhaustedError, match="no active proxies available"):
        pool.get_proxy()


def test_get_proxy_random_with_consume_removes_proxies_until_exhausted(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test consume=True in random mode empties the pool after len(proxies) calls."""
    pool = StaticProxyPool(
        sample_proxies, strategy=RotationStrategy.RANDOM, consume=True
    )

    drawn = [pool.get_proxy() for _ in range(3)]
    assert len(drawn) == 3
    assert set(drawn) == set(sample_proxies)
    assert pool.active_count == 0
    assert pool.is_exhausted is True

    with pytest.raises(PoolExhaustedError):
        pool.get_proxy()


def test_mark_dead_active_proxy_removes_from_active_and_adds_to_dead(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test marking a proxy dead updates active/dead metrics and skips it in rotation."""
    pool = StaticProxyPool(sample_proxies)
    target = sample_proxies[1]

    assert pool.mark_dead(target) is True
    assert pool.active_count == 2
    assert pool.dead_count == 1
    assert pool.dead_proxies == (target,)
    assert target not in pool

    served = [pool.get_proxy(), pool.get_proxy()]
    assert target not in served
    assert set(served) == {sample_proxies[0], sample_proxies[2]}


def test_mark_dead_with_consume_mode_tracks_already_popped_proxy(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test mark_dead records already consumed pool proxies in dead quarantine."""
    pool = StaticProxyPool(sample_proxies, consume=True)
    consumed = pool.get_proxy()

    assert pool.mark_dead(consumed) is True
    assert pool.dead_count == 1
    assert pool.dead_proxies == (consumed,)
    assert pool.mark_dead(consumed) is False


def test_mark_dead_inactive_or_unknown_proxy_returns_false(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test marking an unknown or already dead proxy returns False without errors."""
    pool = StaticProxyPool(sample_proxies)
    target = sample_proxies[0]

    assert pool.mark_dead(target) is True
    assert pool.mark_dead(target) is False

    unknown = ProxyServer(
        protocol=ProxyServerProtocol.HTTP,
        host="99.99.99.99",
        port=8080,
    )
    assert pool.mark_dead(unknown) is False


def test_mark_alive_restores_single_dead_proxy_and_clears_exhausted(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test mark_alive restores a single dead proxy back into active rotation."""
    pool = StaticProxyPool(sample_proxies[:2], loop=False)
    p0 = pool.get_proxy()
    p1 = pool.get_proxy()
    assert pool.is_exhausted is True

    assert pool.mark_dead(p0) is True
    assert pool.mark_alive(p1) is False  # p1 is not dead
    assert pool.mark_alive(p0) is True
    assert pool.dead_count == 0
    assert pool.active_count == 2
    assert pool.is_exhausted is False
    assert pool.get_proxy() == p0


def test_mark_dead_all_proxies_exhausts_pool(sample_proxies: list[ProxyServer]) -> None:
    """Test marking all proxies dead causes subsequent get_proxy to raise PoolExhaustedError."""
    pool = StaticProxyPool(sample_proxies)
    for p in sample_proxies:
        pool.mark_dead(p)

    assert pool.active_count == 0
    assert pool.dead_count == 3
    assert pool.is_exhausted is True
    with pytest.raises(PoolExhaustedError, match="no active proxies available"):
        pool.get_proxy()


def test_reset_restores_all_dead_proxies_and_resets_cursor(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test reset restores pool to initial state."""
    pool = StaticProxyPool(sample_proxies)
    pool.get_proxy()
    pool.mark_dead(sample_proxies[1])

    assert pool.active_count == 2
    assert pool.dead_count == 1

    pool.reset()
    assert pool.active_count == 3
    assert pool.dead_count == 0
    assert pool.dead_proxies == ()
    assert pool.get_proxy() == sample_proxies[0]


def test_collection_magic_methods_len_bool_contains_iter_repr(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test dunder methods: len, bool, in, iter, repr."""
    pool = StaticProxyPool(sample_proxies)
    pool.mark_dead(sample_proxies[2])

    assert len(pool) == 2
    assert bool(pool) is True
    assert sample_proxies[0] in pool
    assert sample_proxies[2] not in pool
    assert list(pool) == sample_proxies[:2]

    repr_str = repr(pool)
    assert "StaticProxyPool" in repr_str
    assert "active=2" in repr_str
    assert "dead=1" in repr_str
    assert "total=3" in repr_str


def test_protocol_conformance_satisfies_proxy_pool_protocol(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test StaticProxyPool satisfies runtime checkable ProxyPoolProtocol."""
    pool: ProxyPoolProtocol = StaticProxyPool(sample_proxies)
    assert isinstance(pool, ProxyPoolProtocol)


def test_mark_dead_when_index_before_cursor_shifts_cursor(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test mark_dead decrements cursor when removing item before cursor."""
    pool = StaticProxyPool(sample_proxies, loop=False)
    p0 = pool.get_proxy()
    assert p0 == sample_proxies[0]

    pool.mark_dead(p0)
    p1 = pool.get_proxy()
    assert p1 == sample_proxies[1]


def test_mark_dead_last_item_without_loop_adjusts_cursor_to_boundary(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test mark_dead on active proxy when loop=False adjusts cursor to boundary."""
    pool = StaticProxyPool(sample_proxies[:2], loop=False)
    pool.get_proxy()
    pool.get_proxy()

    pool.mark_dead(sample_proxies[1])
    assert pool.active_count == 1
    assert pool.is_exhausted is True
    with pytest.raises(PoolExhaustedError):
        pool.get_proxy()


def test_concurrent_access_across_threads_maintains_consistency(
    sample_proxies: list[ProxyServer],
) -> None:
    """Test thread-safety when dozens of threads concurrently call get_proxy."""
    pool = StaticProxyPool(sample_proxies, loop=True)

    def worker(_: int) -> None:
        for _ in range(50):
            p = pool.get_proxy()
            assert isinstance(p, ProxyServer)

    with ThreadPoolExecutor(max_workers=20) as executor:
        futures = [executor.submit(worker, i) for i in range(20)]
        for f in futures:
            f.result()

    assert pool.active_count == 3


def test_from_file_wraps_value_error_into_validation_error(
    tmp_path: Path, mocker: pytest_mock.MockerFixture
) -> None:
    """Test from_file wraps ValueError from ProxyServer.from_file into ValidationError."""
    proxy_file = tmp_path / "proxies.txt"
    proxy_file.write_text("http://1.1.1.1:8080\n", encoding="utf-8")
    mocker.patch.object(ProxyServer, "from_file", side_effect=ValueError("bad row"))

    with pytest.raises(ValidationError, match="Failed to parse proxies from file"):
        StaticProxyPool.from_file(proxy_file)


@pytest.mark.parametrize("field_name", ["loop", "consume", "ignore_invalid"])
@pytest.mark.parametrize("bad_value", ["false", 1, None])
def test_init_and_from_file_reject_non_bool_flags(
    tmp_path: Path,
    sample_proxies: list[ProxyServer],
    field_name: str,
    bad_value: object,
) -> None:
    """Test StaticProxyPool and from_file reject non-bool values for boolean flags."""
    with pytest.raises(ValidationError, match=f"{field_name} must be a bool"):
        StaticProxyPool(sample_proxies, **{field_name: bad_value})  # type: ignore[arg-type]

    proxy_file = tmp_path / "proxies.txt"
    proxy_file.write_text("http://1.1.1.1:8080\n", encoding="utf-8")
    with pytest.raises(ValidationError, match=f"{field_name} must be a bool"):
        StaticProxyPool.from_file(proxy_file, **{field_name: bad_value})  # type: ignore[arg-type]
