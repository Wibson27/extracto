"""Celery application factory."""

from __future__ import annotations

from celery import Celery

from extracto.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "extracto",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    task_soft_time_limit=300,
    task_time_limit=360,
    task_default_queue="extractions",
    task_routes={
        "extracto.worker.tasks.extract": {"queue": "extractions"},
        "extracto.worker.tasks.run_eval": {"queue": "evaluations"},
    },
    include=[
        "extracto.worker.signals",
        "extracto.worker.tasks.extract",
        "extracto.worker.tasks.run_eval",
    ],
)
