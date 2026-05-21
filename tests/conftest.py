"""Root conftest — set test env vars before anything imports config."""

from __future__ import annotations

import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def _set_test_env():
    defaults = {
        "EXTRACTO_DB_HOST": "localhost",
        "EXTRACTO_DB_PORT": "5434",
        "EXTRACTO_DB_NAME": "extracto_test",
        "EXTRACTO_DB_USER": "extracto",
        "EXTRACTO_DB_PASSWORD": "extracto",
        "EXTRACTO_REDIS_URL": "redis://localhost:6381/0",
        "EXTRACTO_CELERY_BROKER_URL": "redis://localhost:6381/1",
        "EXTRACTO_CELERY_RESULT_BACKEND": "redis://localhost:6381/2",
        "EXTRACTO_ADMIN_API_KEY": "ex_admin_test_key",
        "EXTRACTO_ANTHROPIC_API_KEY": "",
        "EXTRACTO_OPENAI_API_KEY": "",
        "EXTRACTO_MINIO_ENDPOINT": "localhost:9000",
        "EXTRACTO_MINIO_ACCESS_KEY": "minioadmin",
        "EXTRACTO_MINIO_SECRET_KEY": "minioadmin",
    }
    for key, value in defaults.items():
        os.environ.setdefault(key, value)
