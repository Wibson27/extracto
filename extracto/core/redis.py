"""Redis connection pool for the API process."""

from __future__ import annotations

import redis.asyncio as aioredis

from extracto.core.config import Settings

_pool: aioredis.Redis | None = None


async def init_redis(settings: Settings) -> aioredis.Redis:
    global _pool
    _pool = aioredis.from_url(
        settings.redis_url,
        decode_responses=True,
        max_connections=20,
    )
    return _pool


async def close_redis() -> None:
    global _pool
    if _pool is not None:
        await _pool.aclose()
        _pool = None


def get_redis_pool() -> aioredis.Redis:
    assert _pool is not None, "Redis not initialized — call init_redis() first"
    return _pool
