"""API key repository."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from extracto.core.security import hash_api_key, verify_api_key
from extracto.models.api_key import ApiKey


class ApiKeyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_raw_key(self, raw_key: str) -> ApiKey | None:
        candidate_hash = hash_api_key(raw_key)
        stmt = select(ApiKey).where(
            ApiKey.key_hash == candidate_hash,
            ApiKey.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        key = result.scalar_one_or_none()
        if key is None:
            return None
        if not verify_api_key(raw_key, key.key_hash):
            return None
        return key

    async def touch_last_used(self, key_id: int) -> None:
        stmt = (
            update(ApiKey)
            .where(ApiKey.id == key_id)
            .values(last_used_at=datetime.now(timezone.utc))
        )
        await self.session.execute(stmt)
