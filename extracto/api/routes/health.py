"""Health check — no auth required."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from extracto.core.config import get_settings
from extracto.core.db import build_async_session_factory
from extracto.core.redis import get_redis_pool

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict:
    status = {"status": "ok", "database": "unknown", "redis": "unknown"}

    try:
        factory = build_async_session_factory(get_settings())
        async with factory() as session:
            await session.execute(text("SELECT 1"))
        status["database"] = "ok"
    except Exception as exc:
        status["database"] = f"error: {exc}"
        status["status"] = "degraded"

    try:
        redis = get_redis_pool()
        await redis.ping()
        status["redis"] = "ok"
    except Exception as exc:
        status["redis"] = f"error: {exc}"
        status["status"] = "degraded"

    return status
