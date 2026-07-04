"""Caching helpers + a ``@cached`` decorator (cache-aside pattern).

The **cache-aside** pattern:
    1. On read, look in the cache first. Hit -> return it.
    2. Miss -> compute from the source of truth (DB), store in cache, return it.
    3. On write, **invalidate** the affected keys so stale data isn't served.

Correct invalidation is the hard part ("there are only two hard things..."), so we
keep keys namespaced and predictable, and invalidate on every mutating path.

All values are JSON-encoded (human-readable, language-neutral). Don't cache
objects that aren't JSON-serializable.
"""

from __future__ import annotations

import functools
import json
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from app.cache.client import redis_client
from app.core.logging import get_logger

log = get_logger(__name__)

T = TypeVar("T")


async def cache_get(key: str) -> Any | None:
    """Return the decoded cached value for ``key``, or ``None`` on a miss."""
    raw = await redis_client.get(key)
    return json.loads(raw) if raw is not None else None


async def cache_set(key: str, value: Any, ttl: int) -> None:
    """Store ``value`` (JSON-encoded) under ``key`` with a TTL in seconds."""
    await redis_client.set(key, json.dumps(value), ex=ttl)


async def invalidate(*keys: str) -> None:
    """Delete specific cache keys (call on the write path)."""
    if keys:
        await redis_client.delete(*keys)


async def invalidate_prefix(prefix: str) -> None:
    """Delete every key starting with ``prefix`` (e.g. all of a project's caches).

    Uses SCAN (not KEYS) so it won't block Redis on large keyspaces.
    """
    async for key in redis_client.scan_iter(match=f"{prefix}*"):
        await redis_client.delete(key)


def cached(*, key_builder: Callable[..., str], ttl: int) -> Callable:
    """Decorator implementing cache-aside for an async function.

    :param key_builder: builds the cache key from the wrapped function's args.
    :param ttl: time-to-live in seconds.

    Example::

        @cached(key_builder=lambda project_id: f"report:project:{project_id}", ttl=300)
        async def get_report(project_id: str) -> dict: ...
    """

    def decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> T:
            key = key_builder(*args, **kwargs)
            hit = await cache_get(key)
            if hit is not None:
                log.debug("cache_hit", key=key)
                return hit
            log.debug("cache_miss", key=key)
            result = await func(*args, **kwargs)
            await cache_set(key, result, ttl)
            return result

        return wrapper

    return decorator
