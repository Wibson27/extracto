"""CLI entry points for the API server and Celery worker."""

from __future__ import annotations

import click
import uvicorn


@click.command()
@click.option("--host", default="0.0.0.0")
@click.option("--port", default=8000, type=int)
@click.option("--reload", is_flag=True, default=False)
def run_api(host: str, port: int, reload: bool) -> None:
    """Start the FastAPI server."""
    uvicorn.run("extracto.api.app:app", host=host, port=port, reload=reload)


@click.command()
@click.option("--concurrency", default=2, type=int)
@click.option("--loglevel", default="info")
def run_worker(concurrency: int, loglevel: str) -> None:
    """Start the Celery worker."""
    from extracto.worker.celery_app import celery_app

    celery_app.worker_main(
        [
            "worker",
            f"--concurrency={concurrency}",
            f"--loglevel={loglevel}",
            "-Q",
            "extractions,evaluations",
        ]
    )
