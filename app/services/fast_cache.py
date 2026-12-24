"""Ultra-swift, tenant-scoped in-memory read cache invalidated immediately on every write."""

from __future__ import annotations

import copy
import threading
import time
from typing import Any

_CACHE_LOCK = threading.Lock()
_CACHE_STORE: dict[tuple[str, str], tuple[float, Any]] = {}
_DEFAULT_TTL_SEC = 30.0
_MAX_ENTRIES = 512


def cache_get(user_id: str, key: str) -> Any | None:
    """Return a deep-copied cached payload for (user_id, key) if unexpired."""
    now = time.monotonic()
    with _CACHE_LOCK:
        hit = _CACHE_STORE.get((user_id, key))
        if hit is None:
            return None
        expires_at, value = hit
        if now > expires_at:
            _CACHE_STORE.pop((user_id, key), None)
            return None
        return copy.deepcopy(value)


def cache_set(user_id: str, key: str, value: Any, *, ttl_sec: float = _DEFAULT_TTL_SEC) -> None:
    """Store a deep-copied payload scoped strictly to user_id."""
    expires_at = time.monotonic() + ttl_sec
    with _CACHE_LOCK:
        if len(_CACHE_STORE) >= _MAX_ENTRIES:
            _CACHE_STORE.clear()
        _CACHE_STORE[(user_id, key)] = (expires_at, copy.deepcopy(value))


def invalidate_user_cache(user_id: str) -> None:
    """Immediately evict all cached views for a user after any write mutation."""
    with _CACHE_LOCK:
        stale_keys = [k for k in _CACHE_STORE if k[0] == user_id]
        for k in stale_keys:
            _CACHE_STORE.pop(k, None)


def clear_all_fast_cache() -> None:
    """Clear the entire read cache (used in automated tests)."""
    with _CACHE_LOCK:
        _CACHE_STORE.clear()


def fast_cache_stats() -> dict[str, int]:
    """Return lightweight observability stats for the in-memory read cache."""
    now = time.monotonic()
    with _CACHE_LOCK:
        live = sum(1 for exp, _ in _CACHE_STORE.values() if exp >= now)
        return {"entries": live, "max_entries": _MAX_ENTRIES}
