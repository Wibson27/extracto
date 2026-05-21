"""Evaluation repositories — ground truth, eval runs, results."""

from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from extracto.models.evaluation import EvalResult, EvalRun, GroundTruth


class GroundTruthRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, gt: GroundTruth) -> GroundTruth:
        self.session.add(gt)
        await self.session.flush()
        await self.session.refresh(gt)
        return gt

    async def get_by_public_id(self, public_id: uuid.UUID) -> GroundTruth | None:
        stmt = select(GroundTruth).where(GroundTruth.public_id == public_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_checksum(self, checksum: str) -> GroundTruth | None:
        stmt = select(GroundTruth).where(GroundTruth.checksum_sha256 == checksum)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(
        self, *, offset: int = 0, limit: int = 20
    ) -> tuple[Sequence[GroundTruth], int]:
        count_q = select(func.count()).select_from(GroundTruth)
        total = (await self.session.execute(count_q)).scalar_one()
        items_q = (
            select(GroundTruth)
            .order_by(GroundTruth.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        items = (await self.session.execute(items_q)).scalars().all()
        return items, total

    async def count(self) -> int:
        q = select(func.count()).select_from(GroundTruth)
        return (await self.session.execute(q)).scalar_one()

    async def delete(self, gt: GroundTruth) -> None:
        await self.session.delete(gt)
        await self.session.flush()


class EvalRunRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, run: EvalRun) -> EvalRun:
        self.session.add(run)
        await self.session.flush()
        await self.session.refresh(run)
        return run

    async def get_by_public_id(self, public_id: uuid.UUID) -> EvalRun | None:
        stmt = (
            select(EvalRun)
            .options(selectinload(EvalRun.results))
            .where(EvalRun.public_id == public_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(
        self, *, offset: int = 0, limit: int = 20
    ) -> tuple[Sequence[EvalRun], int]:
        count_q = select(func.count()).select_from(EvalRun)
        total = (await self.session.execute(count_q)).scalar_one()
        items_q = (
            select(EvalRun)
            .order_by(EvalRun.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        items = (await self.session.execute(items_q)).scalars().all()
        return items, total
