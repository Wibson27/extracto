"""Extraction routes — upload invoices and get structured data back.

POST /extract    — upload file, dispatch async extraction, return 202
GET  /extractions       — list all extractions
GET  /extractions/{id}  — get full extraction result
DELETE /extractions/{id} — delete an extraction
"""

from __future__ import annotations

import hashlib
import uuid

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from extracto.api.deps import apply_rate_limit, get_session
from extracto.core.config import get_settings
from extracto.core.exceptions import NotFoundError, UnsupportedFileType
from extracto.core.storage import upload_file
from extracto.models.api_key import ApiKey
from extracto.models.extraction import Extraction
from extracto.repositories.extraction import ExtractionRepository
from extracto.schemas.common import PaginatedResponse
from extracto.schemas.extraction import ExtractionRead, ExtractionSummary
from extracto.services.extraction.text_extractor import SUPPORTED_MIME_TYPES

router = APIRouter(tags=["extractions"])


@router.post("/extract", status_code=202, response_model=ExtractionSummary)
async def extract_invoice(
    file: Annotated[UploadFile, File(description="Invoice file (PDF, image, or text)")],
    session: Annotated[AsyncSession, Depends(get_session)],
    api_key: Annotated[ApiKey, Depends(apply_rate_limit)],
    provider: Annotated[str | None, Form()] = None,
    model: Annotated[str | None, Form()] = None,
) -> ExtractionSummary:
    """Upload an invoice for async extraction."""
    settings = get_settings()
    content = await file.read()
    mime_type = file.content_type or "application/octet-stream"

    if mime_type not in SUPPORTED_MIME_TYPES:
        raise UnsupportedFileType(
            f"Unsupported: {mime_type}. Supported: {', '.join(sorted(SUPPORTED_MIME_TYPES))}"
        )

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise UnsupportedFileType(f"File exceeds {settings.max_upload_size_mb}MB limit")

    checksum = hashlib.sha256(content).hexdigest()
    public_id = uuid.uuid4()
    storage_key = f"invoices/{public_id}/{file.filename or 'upload'}"

    # Upload to MinIO
    upload_file(settings.minio_bucket, storage_key, content, mime_type)

    # Create extraction record
    extraction = Extraction(
        public_id=public_id,
        original_filename=file.filename or "untitled",
        mime_type=mime_type,
        file_size_bytes=len(content),
        storage_key=storage_key,
        checksum_sha256=checksum,
        status="pending",
    )
    repo = ExtractionRepository(session)
    extraction = await repo.create(extraction)

    # Dispatch async task
    from extracto.worker.tasks.extract import extract_invoice_task

    extract_invoice_task.delay(
        extraction_id=extraction.id,
        storage_key=storage_key,
        mime_type=mime_type,
        provider_name=provider,
        model_name=model,
    )

    return ExtractionSummary.model_validate(extraction)


@router.get("/extractions", response_model=PaginatedResponse[ExtractionSummary])
async def list_extractions(
    session: Annotated[AsyncSession, Depends(get_session)],
    api_key: Annotated[ApiKey, Depends(apply_rate_limit)],
    offset: int = 0,
    limit: int = 20,
) -> PaginatedResponse[ExtractionSummary]:
    repo = ExtractionRepository(session)
    items, total = await repo.list_all(offset=offset, limit=limit)
    return PaginatedResponse(
        items=[ExtractionSummary.model_validate(e) for e in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/extractions/{extraction_id}", response_model=ExtractionRead)
async def get_extraction(
    extraction_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    api_key: Annotated[ApiKey, Depends(apply_rate_limit)],
) -> ExtractionRead:
    repo = ExtractionRepository(session)
    extraction = await repo.get_by_public_id(extraction_id)
    if extraction is None:
        raise NotFoundError(f"Extraction '{extraction_id}' not found")
    return ExtractionRead.model_validate(extraction)


@router.delete("/extractions/{extraction_id}", status_code=204)
async def delete_extraction(
    extraction_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    api_key: Annotated[ApiKey, Depends(apply_rate_limit)],
) -> None:
    repo = ExtractionRepository(session)
    extraction = await repo.get_by_public_id(extraction_id)
    if extraction is None:
        raise NotFoundError(f"Extraction '{extraction_id}' not found")
    await repo.delete(extraction)
