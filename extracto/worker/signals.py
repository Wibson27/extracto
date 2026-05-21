"""Celery worker signals — initialize shared resources on startup.

MinIO must be initialized before any task can download or upload files.
This runs once per worker process (not per task).
"""

from __future__ import annotations

import structlog
from celery.signals import worker_init

from extracto.core.config import get_settings
from extracto.core.logging import configure_logging
from extracto.core.storage import init_storage

logger = structlog.get_logger()


@worker_init.connect
def on_worker_init(**kwargs) -> None:
    """Initialize logging and MinIO when the worker starts."""
    configure_logging()
    settings = get_settings()
    init_storage(settings)
    logger.info("worker_initialized", minio_endpoint=settings.minio_endpoint)
