"""Async Redis client (connection pool) + FastAPI dependency.

Redis is used for three things in this project — caching, rate-limit storage, and
pub/sub for WebSocket fan-out. They all share **one** connection pool created at
startup and closed on shutdown (lifespan in ``app.main``).

``redis.asyncio`` gives us an async client. ``decode_responses=True`` makes it
return ``str`` instead of ``bytes`` for convenience (we store JSON strings).
"""

from __future__ import annotations

from redis.asyncio import Redis, from_url

from app.core.config import get_settings

settings = get_settings()

# A single shared client/pool for the process. `redis-py`'s async client is safe
# to share across coroutines (unlike a SQLAlchemy session).
redis_client: Redis = from_url(
    settings.redis_url,
    decode_responses=True,
    health_check_interval=30,
)


async def get_redis() -> Redis:
    """FastAPI dependency returning the shared async Redis client."""
    return redis_client


async def close_redis() -> None:
    """Close the Redis connection pool. Called on application shutdown."""
    await redis_client.aclose()
