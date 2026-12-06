"""Thread-safe static proxy pool implementation."""

import random
import threading
from collections import deque
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Self

from proxy_string import (
    ProxyServer,
    ProxyServerProtocol,
    ProxyStringError,
    ProxyStringFormat,
)

from prostor.enums import RotationStrategy
from prostor.exceptions import PoolExhaustedError, ValidationError
from prostor.types import ConfigPathInput, ProtocolInput, RotationStrategyInput
from prostor.validators import validate_bool, validate_protocol


def _normalize_strategy(strategy: RotationStrategyInput) -> RotationStrategy:
    """Validate and normalize rotation strategy input."""
    if isinstance(strategy, RotationStrategy):
        return strategy
    try:
        return RotationStrategy(str(strategy).strip().lower())
    except ValueError as err:
        raise ValidationError(f"Unknown rotation strategy: '{strategy}'.") from err


def _parse_proxy_item(
    item: object,
    *,
    resolved_protocol: ProxyServerProtocol | None,
    string_format: ProxyStringFormat | None,
    ignore_invalid: bool,
) -> ProxyServer | None:
    """Parse a single ProxyServer or string item, returning None for comments/skipped rows."""
    if isinstance(item, ProxyServer):
        return (
            item.with_protocol(resolved_protocol)
            if resolved_protocol is not None and item.protocol != resolved_protocol
            else item
        )
    if not isinstance(item, str):
        raise ValidationError(
            f"Expected ProxyServer or str, got {type(item).__name__}."
        )
    stripped = item.strip()
    if not stripped or stripped.startswith("#"):
        return None
    try:
        return ProxyServer.from_string(
            stripped,
            string_format=string_format,
            protocol=resolved_protocol,
        )
    except (ProxyStringError, ValueError) as err:
        if ignore_invalid:
            return None
        raise ValidationError(
            f"Failed to parse proxy string '{stripped}': {err}"
        ) from err


def _parse_proxies(
    proxies: Iterable[ProxyServer | str],
    *,
    resolved_protocol: ProxyServerProtocol | None,
    string_format: ProxyStringFormat | None,
    ignore_invalid: bool,
) -> list[ProxyServer]:
    """Parse, validate, and deduplicate an iterable of ProxyServer or string objects."""
    if isinstance(proxies, (str, bytes, bytearray)):
        raise ValidationError(
            "proxies must be an iterable of ProxyServer or str, not a single string."
        )

    parsed_proxies: list[ProxyServer] = []
    for item in proxies:
        parsed = _parse_proxy_item(
            item,
            resolved_protocol=resolved_protocol,
            string_format=string_format,
            ignore_invalid=ignore_invalid,
        )
        if parsed is not None:
            parsed_proxies.append(parsed)

    unique_proxies = list(dict.fromkeys(parsed_proxies))
    if not unique_proxies:
        raise ValidationError(
            "Proxy pool cannot be initialized with an empty proxy list."
        )
    return unique_proxies


class StaticProxyPool:
    """Thread-safe pool for rotating static proxies.

    Manages an in-memory collection of unique static proxy servers with support for
    round-robin and random rotation, looping vs. one-pass exhaustion, consumption mode,
    and per-proxy dead quarantine tracking.
    """

    def __init__(
        self,
        proxies: Iterable[ProxyServer | str],
        *,
        strategy: RotationStrategyInput = RotationStrategy.ROUND_ROBIN,
        loop: bool = True,
        consume: bool = False,
        protocol: ProtocolInput | None = None,
        string_format: ProxyStringFormat | None = None,
        ignore_invalid: bool = False,
    ) -> None:
        """Initialize StaticProxyPool from an iterable of ProxyServer or string objects.

        Args:
            proxies: Iterable of ProxyServer instances or proxy connection strings.
                Duplicate proxies are deduplicated while preserving insertion order.
            strategy: Selection strategy for get_proxy() ('round_robin' or 'random').
            loop: If True, rotation wraps around indefinitely (or samples with replacement
                in random mode). If False (and consume=False), each active proxy is
                served at most once before PoolExhaustedError is raised.
            consume: If True, proxies are popped from the active pool upon retrieval.
            protocol: Optional protocol override applied to loaded proxies.
            string_format: Optional explicit ProxyStringFormat hint for string rows.
            ignore_invalid: If True, malformed string rows are skipped instead of
                raising ValidationError.

        Raises:
            ValidationError: If proxies is a bare string, empty, contains invalid items
                (with ignore_invalid=False), or strategy/protocol is invalid.
        """
        self._strategy = _normalize_strategy(strategy)
        resolved_protocol = (
            validate_protocol(protocol) if protocol is not None else None
        )
        validated_loop = validate_bool(loop, field_name="loop")
        validated_consume = validate_bool(consume, field_name="consume")
        validated_ignore_invalid = validate_bool(
            ignore_invalid, field_name="ignore_invalid"
        )
        unique_proxies = _parse_proxies(
            proxies,
            resolved_protocol=resolved_protocol,
            string_format=string_format,
            ignore_invalid=validated_ignore_invalid,
        )

        self._loop = validated_loop
        self._consume = validated_consume

        self._initial: tuple[ProxyServer, ...] = tuple(unique_proxies)
        self._initial_set: frozenset[ProxyServer] = frozenset(unique_proxies)
        self._active: deque[ProxyServer] = self._build_active_queue()
        self._dead: set[ProxyServer] = set()
        self._cursor: int = 0
        self._lock = threading.RLock()

    def _build_active_queue(self) -> deque[ProxyServer]:
        """Build initial/reset active queue respecting random non-looping order."""
        if (
            self._strategy == RotationStrategy.RANDOM
            and not self._loop
            and not self._consume
        ):
            return deque(random.sample(self._initial, len(self._initial)))
        return deque(self._initial)

    @classmethod
    def from_file(
        cls,
        file_path: ConfigPathInput,
        *,
        strategy: RotationStrategyInput = RotationStrategy.ROUND_ROBIN,
        loop: bool = True,
        consume: bool = False,
        protocol: ProtocolInput | None = None,
        string_format: ProxyStringFormat | None = None,
        encoding: str = "utf-8",
        ignore_invalid: bool = False,
    ) -> Self:
        """Create a StaticProxyPool by reading proxy strings from a file.

        Args:
            file_path: Path to the proxy text file.
            strategy: Selection strategy for get_proxy(). Defaults to ROUND_ROBIN.
            loop: Whether rotation wraps around. Defaults to True.
            consume: Whether proxies are removed upon return. Defaults to False.
            protocol: Optional protocol override for all rows (e.g. HTTP, SOCKS5).
            string_format: Optional explicit ProxyStringFormat for rows.
            encoding: Text file encoding. Defaults to 'utf-8'.
            ignore_invalid: If True, lines that cannot be parsed are ignored.
                If False, raises ValidationError.

        Returns:
            StaticProxyPool: Initialized pool containing all unique parsed proxies.

        Raises:
            FileNotFoundError: If the specified file does not exist.
            UnicodeDecodeError: If the file cannot be decoded with the given encoding.
            ValidationError: If strategy or protocol is invalid, a malformed proxy row
                is encountered with ignore_invalid=False, or no valid proxies are found.
        """
        resolved_strategy = _normalize_strategy(strategy)
        resolved_protocol = (
            validate_protocol(protocol) if protocol is not None else None
        )
        resolved_loop = validate_bool(loop, field_name="loop")
        resolved_consume = validate_bool(consume, field_name="consume")
        resolved_ignore_invalid = validate_bool(
            ignore_invalid, field_name="ignore_invalid"
        )
        resolved_path = Path(file_path)

        try:
            proxies = list(
                ProxyServer.from_file(
                    resolved_path,
                    string_format=string_format,
                    protocol=resolved_protocol,
                    encoding=encoding,
                    ignore_invalid=resolved_ignore_invalid,
                )
            )
        except UnicodeError:
            raise
        except (ProxyStringError, ValueError) as err:
            raise ValidationError(
                f"Failed to parse proxies from file '{resolved_path}': {err}"
            ) from err

        return cls(
            proxies,
            strategy=resolved_strategy,
            loop=resolved_loop,
            consume=resolved_consume,
        )

    @property
    def total_count(self) -> int:
        """Return the total number of unique proxies initially loaded into the pool."""
        return len(self._initial)

    @property
    def active_count(self) -> int:
        """Return the number of currently active proxies available in the pool."""
        with self._lock:
            return len(self._active)

    @property
    def dead_count(self) -> int:
        """Return the number of proxies currently marked as dead."""
        with self._lock:
            return len(self._dead)

    @property
    def dead_proxies(self) -> tuple[ProxyServer, ...]:
        """Return a snapshot tuple of proxies currently marked as dead."""
        with self._lock:
            return tuple(p for p in self._initial if p in self._dead)

    @property
    def strategy(self) -> RotationStrategy:
        """Return the configured rotation strategy."""
        return self._strategy

    @property
    def loop(self) -> bool:
        """Return whether rotation wraps around when reaching the end."""
        return self._loop

    @property
    def consume(self) -> bool:
        """Return whether proxies are removed from the pool upon retrieval."""
        return self._consume

    @property
    def is_exhausted(self) -> bool:
        """Return True if no proxies can currently be retrieved by get_proxy()."""
        with self._lock:
            if not self._active:
                return True
            return (
                not self._consume
                and not self._loop
                and self._cursor >= len(self._active)
            )

    def get_proxy(self) -> ProxyServer:
        """Get a proxy server from the pool according to the configured rotation strategy.

        Returns:
            ProxyServer: Selected proxy connection instance.

        Raises:
            PoolExhaustedError: If no active proxies remain available to return.
        """
        with self._lock:
            if not self._active:
                raise PoolExhaustedError(
                    "Proxy pool is exhausted: no active proxies available."
                )

            if self._strategy == RotationStrategy.RANDOM:
                if self._consume:
                    idx = random.randrange(len(self._active))
                    proxy = self._active[idx]
                    del self._active[idx]
                    return proxy
                if self._loop:
                    return random.choice(self._active)

            # Cursor-based traversal (ROUND_ROBIN non-consume, or RANDOM with loop=False)
            if self._consume:
                return self._active.popleft()

            if self._cursor >= len(self._active):
                raise PoolExhaustedError(
                    "Proxy pool is exhausted: all proxies have been returned without loop."
                )

            proxy = self._active[self._cursor]
            self._cursor += 1
            if self._loop and self._cursor >= len(self._active):
                self._cursor = 0
            return proxy

    def mark_dead(self, proxy: ProxyServer) -> bool:
        """Mark a proxy as dead and remove it from active rotation.

        Works both for active proxies and for proxies already popped via consume=True.

        Args:
            proxy: ProxyServer instance to mark as dead.

        Returns:
            bool: True if the proxy belonged to this pool and was newly marked dead,
                False if it is unknown or already marked dead.
        """
        with self._lock:
            if proxy not in self._initial_set or proxy in self._dead:
                return False

            try:
                idx = self._active.index(proxy)
            except ValueError:
                # Already popped in consume=True mode; still record in dead quarantine.
                self._dead.add(proxy)
                return True

            del self._active[idx]
            self._dead.add(proxy)

            if idx < self._cursor:
                self._cursor -= 1

            if self._active and self._cursor >= len(self._active):
                self._cursor = 0 if self._loop else len(self._active)

            return True

    def mark_alive(self, proxy: ProxyServer) -> bool:
        """Restore a single quarantined proxy back into active rotation.

        Args:
            proxy: ProxyServer instance previously marked as dead.

        Returns:
            bool: True if the proxy was dead and restored to active rotation, False otherwise.
        """
        with self._lock:
            if proxy not in self._dead:
                return False
            self._dead.remove(proxy)
            self._active.append(proxy)
            return True

    def reset(self) -> None:
        """Restore all proxies back to active rotation and reset the rotation cursor."""
        with self._lock:
            self._active = self._build_active_queue()
            self._dead.clear()
            self._cursor = 0

    def __len__(self) -> int:
        """Return the number of currently active proxies."""
        with self._lock:
            return len(self._active)

    def __bool__(self) -> bool:
        """Return True if there are active proxies in the pool, False otherwise."""
        with self._lock:
            return bool(self._active)

    def __contains__(self, proxy: object) -> bool:
        """Check if a proxy is currently active in the pool."""
        with self._lock:
            return proxy in self._active

    def __iter__(self) -> Iterator[ProxyServer]:
        """Iterate over a shallow snapshot copy of active proxies."""
        with self._lock:
            snapshot = list(self._active)
        return iter(snapshot)

    def __repr__(self) -> str:
        """Return a developer-friendly representation of the proxy pool."""
        with self._lock:
            active_cnt = len(self._active)
            dead_cnt = len(self._dead)
        return (
            f"StaticProxyPool(active={active_cnt}, dead={dead_cnt}, total={self.total_count}, "
            f"strategy={self._strategy.value!r}, loop={self._loop}, consume={self._consume})"
        )
