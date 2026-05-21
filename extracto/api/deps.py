"""FastAPI dependency injection — session, auth, rate limiting."""

from __future__ import annotations

import time
from typing import Annotated

import structlog
from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from extracto.core.config import Settings, get_settings
from extracto.core.db import build_async_session_factory
from extracto.core.exceptions import AuthenticationError, RateLimitExceeded
from extracto.core.redis import get_redis_pool
from extracto.models.api_key import ApiKey
from extracto.repositories.api_key import ApiKeyRepository

logger = structlog.get_logger()

_session_factory = None


def _get_session_factory():
    global _session_factory
    if _session_factory is None:
        _session_factory = build_async_session_factory(get_settings())
    return _session_factory


async def get_session():
    factory = _get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_current_api_key(
    session: Annotated[AsyncSession, Depends(get_session)],
    x_api_key: Annotated[str, Header(alias="X-API-Key")],
) -> ApiKey:
    """Authenticate via API key."""
    repo = ApiKeyRepository(session)
    api_key = await repo.get_by_raw_key(x_api_key)
    if api_key is None:
        raise AuthenticationError("Invalid or inactive API key")
    await repo.touch_last_used(api_key.id)
    return api_key


async def require_admin(
    settings: Annotated[Settings, Depends(get_settings)],
    x_api_key: Annotated[str, Header(alias="X-API-Key")],
) -> None:
    if x_api_key != settings.admin_api_key:
        raise AuthenticationError("Invalid admin API key")


async def apply_rate_limit(
    api_key: Annotated[ApiKey, Depends(get_current_api_key)],
) -> ApiKey:
    """Sliding window rate limiter using Redis sorted sets."""
    redis = get_redis_pool()
    window_key = f"rl:{api_key.key_prefix}"
    now = time.time()
    window_start = now - 60.0

    pipe = redis.pipeline(transaction=True)
    pipe.zremrangebyscore(window_key, "-inf", window_start)
    pipe.zcard(window_key)
    pipe.zadd(window_key, {str(now): now})
    pipe.expire(window_key, 120)
    results = await pipe.execute()

    current_count = results[1]
    if current_count >= api_key.rate_limit_rpm:
        raise RateLimitExceeded(
            f"Rate limit exceeded: {api_key.rate_limit_rpm} requests per minute"
        )

    return api_key
