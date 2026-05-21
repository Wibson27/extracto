"""API key management routes — admin only.

POST   /api-keys          — create a new API key
GET    /api-keys           — list all keys (prefix only)
DELETE /api-keys/{prefix}  — revoke a key
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from extracto.api.deps import get_session, require_admin
from extracto.core.security import extract_prefix, generate_api_key, hash_api_key
from extracto.models.api_key import ApiKey

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class ApiKeyCreate(BaseModel):
    label: str = Field(default="default", max_length=128)


class ApiKeyRead(BaseModel):
    key_prefix: str
    label: str | None
    rate_limit_rpm: int
    is_active: bool
    created_at: str

    model_config = {"from_attributes": True}


class ApiKeyCreatedResponse(BaseModel):
    key: ApiKeyRead
    raw_key: str


@router.post("", status_code=201, response_model=ApiKeyCreatedResponse)
async def create_api_key(
    data: ApiKeyCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> ApiKeyCreatedResponse:
    raw_key = generate_api_key()
    api_key = ApiKey(
        key_hash=hash_api_key(raw_key),
        key_prefix=extract_prefix(raw_key),
        label=data.label,
    )
    session.add(api_key)
    await session.flush()
    await session.refresh(api_key)

    return ApiKeyCreatedResponse(
        key=ApiKeyRead(
            key_prefix=api_key.key_prefix,
            label=api_key.label,
            rate_limit_rpm=api_key.rate_limit_rpm,
            is_active=api_key.is_active,
            created_at=api_key.created_at.isoformat(),
        ),
        raw_key=raw_key,
    )


@router.get("", response_model=list[ApiKeyRead])
async def list_api_keys(
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> list[ApiKeyRead]:
    result = await session.execute(select(ApiKey).order_by(ApiKey.created_at.desc()))
    return [ApiKeyRead.model_validate(k) for k in result.scalars().all()]


@router.delete("/{prefix}", status_code=204)
async def revoke_api_key(
    prefix: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> None:
    result = await session.execute(
        select(ApiKey).where(ApiKey.key_prefix == prefix)
    )
    api_key = result.scalar_one_or_none()
    if api_key is None:
        from extracto.core.exceptions import NotFoundError
        raise NotFoundError(f"API key with prefix '{prefix}' not found")
    api_key.is_active = False
