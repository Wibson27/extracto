"""Extraction repository — async CRUD for extractions."""

from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from extracto.models.extraction import Extraction


class ExtractionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, extraction: Extraction) -> Extraction:
        self.session.add(extraction)
        await self.session.flush()
        await self.session.refresh(extraction)
        return extraction

    async def get_by_public_id(self, public_id: uuid.UUID) -> Extraction | None:
        stmt = (
            select(Extraction)
            .options(selectinload(Extraction.line_items))
            .where(Extraction.public_id == public_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(
        self, *, offset: int = 0, limit: int = 20
    ) -> tuple[Sequence[Extraction], int]:
        count_q = select(func.count()).select_from(Extraction)
        total = (await self.session.execute(count_q)).scalar_one()

        items_q = (
            select(Extraction)
            .order_by(Extraction.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        items = (await self.session.execute(items_q)).scalars().all()
        return items, total

    async def delete(self, extraction: Extraction) -> None:
        await self.session.delete(extraction)
        await self.session.flush()
