"""Async and sync SQLAlchemy engine/session factories.

Async (asyncpg) for the API process.
Sync (psycopg) for Celery workers.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, contextmanager
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker

from extracto.core.config import Settings


def build_async_engine(settings: Settings):
    return create_async_engine(
        settings.dsn_async,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
    )


def build_async_session_factory(settings: Settings) -> async_sessionmaker[AsyncSession]:
    engine = build_async_engine(settings)
    return async_sessionmaker(engine, expire_on_commit=False)


def build_sync_engine(settings: Settings):
    return create_engine(
        settings.dsn_sync,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
    )


def build_sync_session_factory(settings: Settings) -> sessionmaker[Session]:
    engine = build_sync_engine(settings)
    return sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def async_session_ctx(settings: Settings) -> AsyncIterator[AsyncSession]:
    factory = build_async_session_factory(settings)
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@contextmanager
def sync_session_ctx(settings: Settings) -> Iterator[Session]:
    factory = build_sync_session_factory(settings)
    with factory() as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
