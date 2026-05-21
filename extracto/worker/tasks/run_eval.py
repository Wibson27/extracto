"""Celery task — run evaluation suite against ground truth."""

from __future__ import annotations

import structlog
from sqlalchemy import update

from extracto.core.config import get_settings
from extracto.core.db import sync_session_ctx
from extracto.models.evaluation import EvalRun
from extracto.services.evaluation.runner import EvalRunner
from extracto.worker.celery_app import celery_app

logger = structlog.get_logger()


@celery_app.task(
    name="extracto.worker.tasks.run_eval",
    bind=True,
    max_retries=0,
)
def run_eval_task(self, *, eval_run_id: int) -> dict:
    """Execute a full evaluation run."""
    settings = get_settings()
    log = logger.bind(eval_run_id=eval_run_id)
    log.info("eval_run_start")

    try:
        with sync_session_ctx(settings) as session:
            eval_run = session.get(EvalRun, eval_run_id)
            if eval_run is None:
                return {"status": "failed", "reason": "eval_run_not_found"}

            runner = EvalRunner(session)
            eval_run = runner.run(eval_run)

            log.info(
                "eval_run_complete",
                f1=eval_run.f1_score,
                accuracy=eval_run.accuracy,
            )

            return {
                "status": eval_run.status,
                "f1_score": eval_run.f1_score,
                "accuracy": eval_run.accuracy,
                "samples": eval_run.completed_samples,
            }

    except Exception as exc:
        log.error("eval_run_failed", error=str(exc))
        with sync_session_ctx(settings) as session:
            session.execute(
                update(EvalRun)
                .where(EvalRun.id == eval_run_id)
                .values(status="failed", error_message=str(exc)[:2048])
            )
        return {"status": "failed", "error": str(exc)}
