"""Bounded in-process caches for short-lived sourcing evidence.

The public sourcing flow may safely reuse *public* search results and verified
source snapshots for a few minutes. This module deliberately stays small and
dependency-free: one process, one bounded LRU map and an in-flight registry so
concurrent requests for the same key share one upstream call.

The cache is process-local and is cleared on restart. A failing
loader is never stored as a value and all waiters observe the failure, so the
next request can retry normally.

Cached values are JSON-like and are copied on read so callers cannot mutate the
shared snapshot (for example by extending a page list with price-search rows).
"""

from __future__ import annotations

import copy
from collections import OrderedDict
from threading import Event, Lock
from time import monotonic
from typing import Callable, Generic, Hashable, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class EvidenceCache(Generic[K, V]):
    """Bounded TTL cache with single-flight loading for one key."""

    def __init__(self, *, capacity: int, ttl: float, clock: Callable[[], float] = monotonic):
        if capacity < 1:
            raise ValueError("capacity must be positive")
        if ttl <= 0:
            raise ValueError("ttl must be positive")
        self.capacity = capacity
        self.ttl = ttl
        self._clock = clock
        self._entries: OrderedDict[K, tuple[float, V]] = OrderedDict()
        self._inflight: dict[K, _Flight[V]] = {}
        self._lock = Lock()

    def __len__(self) -> int:
        with self._lock:
            self._purge_expired_locked()
            return len(self._entries)

    def get(self, key: K) -> V | None:
        with self._lock:
            value = self._live_value_locked(key)
        return copy.deepcopy(value) if value is not None else None

    def put(self, key: K, value: V) -> None:
        value = copy.deepcopy(value)
        with self._lock:
            self._put_locked(key, value)

    def discard(self, key: K) -> None:
        """Remove one key; in-flight work for it is left to finish normally."""
        with self._lock:
            self._entries.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def get_or_load(self, key: K, loader: Callable[[], V]) -> V:
        """Return one shared value for concurrent callers of the same key.

        ``loader`` runs at most once at a time per key. Its value is cached;
        ``None`` means "do not cache" (for example an empty search result). If
        it raises, every waiter re-raises the same failure, nothing is cached,
        and a later call runs the loader again.
        """

        with self._lock:
            cached = self._live_value_locked(key)
            if cached is not None:
                return copy.deepcopy(cached)
            flight = self._inflight.get(key)
            leader = flight is None
            if leader:
                flight = _Flight()
                self._inflight[key] = flight

        if not leader:
            flight.done.wait()
            if flight.error is not None:
                raise flight.error
            return copy.deepcopy(flight.value)

        try:
            value = copy.deepcopy(loader())
            with self._lock:
                if value is not None:
                    self._put_locked(key, value)
                flight.value = value
        except BaseException as exc:
            flight.error = exc
            raise
        finally:
            with self._lock:
                self._inflight.pop(key, None)
            flight.done.set()
        return copy.deepcopy(value)

    def _live_value_locked(self, key: K) -> V | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if expires_at <= self._clock():
            del self._entries[key]
            return None
        self._entries.move_to_end(key)
        return value

    def _put_locked(self, key: K, value: V) -> None:
        self._entries[key] = (self._clock() + self.ttl, value)
        self._entries.move_to_end(key)
        while len(self._entries) > self.capacity:
            self._entries.popitem(last=False)

    def _purge_expired_locked(self) -> None:
        now = self._clock()
        expired = [key for key, (expires_at, _) in self._entries.items() if expires_at <= now]
        for key in expired:
            del self._entries[key]


class _Flight(Generic[V]):
    __slots__ = ("done", "value", "error")

    def __init__(self) -> None:
        self.done = Event()
        self.value: V | None = None
        self.error: BaseException | None = None
