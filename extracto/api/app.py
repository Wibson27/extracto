"""FastAPI application factory."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse

from extracto.core.config import get_settings
from extracto.core.exceptions import ExtractoError
from extracto.core.logging import configure_logging
from extracto.core.redis import close_redis, init_redis
from extracto.core.storage import init_storage
from extracto.schemas.common import ErrorResponse

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()
    logger.info("api_startup")

    await init_redis(settings)
    init_storage(settings)

    yield

    await close_redis()
    logger.info("api_shutdown")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Extracto",
        summary="LLM-powered invoice extraction with evaluation suite",
        version="0.1.0",
        lifespan=lifespan,
        default_response_class=ORJSONResponse,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # ── CORS ─────────────────────────────────────────────────────────
    origins = [o.strip() for o in settings.cors_origins.split(",")]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Exception handlers ───────────────────────────────────────────
    @app.exception_handler(ExtractoError)
    async def domain_error_handler(_req: Request, exc: ExtractoError) -> ORJSONResponse:
        body = ErrorResponse(error=exc.__class__.__name__, detail=str(exc))
        return ORJSONResponse(status_code=exc.status_code, content=body.model_dump())

    # ── Routes ───────────────────────────────────────────────────────
    from extracto.api.routes.api_keys import router as api_keys_router
    from extracto.api.routes.extractions import router as extractions_router
    from extracto.api.routes.evaluation import router as evaluation_router
    from extracto.api.routes.health import router as health_router

    app.include_router(health_router)
    app.include_router(api_keys_router)
    app.include_router(extractions_router)
    app.include_router(evaluation_router)

    return app


app = create_app()
