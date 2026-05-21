"""Alembic environment configuration.

Uses the application Settings to build the database URL, so the same
EXTRACTO_DB_* env vars work both on the host and inside Docker.
Falls back to the sqlalchemy.url in alembic.ini if Settings fails.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, engine_from_config, pool

from extracto.models.base import Base
import extracto.models  # noqa: F401 — register all models

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_url() -> str:
    """Build DB URL from app settings, fall back to alembic.ini."""
    try:
        from extracto.core.config import get_settings
        return get_settings().dsn_sync
    except Exception:
        return config.get_main_option("sqlalchemy.url", "")


def run_migrations_offline() -> None:
    url = _get_url()
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(_get_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
