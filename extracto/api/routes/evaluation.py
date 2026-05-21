"""Evaluation routes — ground truth management and eval runs.

POST /ground-truths          — upload labeled invoice + expected data
GET  /ground-truths          — list all ground truth samples
POST /evaluate               — start eval run (async)
GET  /evaluate               — list eval runs
GET  /evaluate/{id}          — get eval run with metrics
GET  /evaluate/{id}/results  — per-sample results
"""

from __future__ import annotations

import hashlib
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from extracto.api.deps import get_session, require_admin
from extracto.core.config import get_settings
from extracto.core.exceptions import ConflictError, NotFoundError
from extracto.core.storage import upload_file
from extracto.models.evaluation import EvalRun, GroundTruth
from extracto.repositories.evaluation import EvalRunRepository, GroundTruthRepository
from extracto.schemas.common import PaginatedResponse
from extracto.schemas.evaluation import (
    EvalResultRead,
    EvalRunCreate,
    EvalRunRead,
    EvalRunSummary,
    GroundTruthCreate,
    GroundTruthRead,
)

router = APIRouter(tags=["evaluation"])


# ── Ground Truth ─────────────────────────────────────────────────────


@router.post("/ground-truths", status_code=201, response_model=GroundTruthRead)
async def create_ground_truth(
    file: Annotated[UploadFile, File(description="Labeled invoice file")],
    label: Annotated[str, Form()],
    expected_fields: Annotated[str, Form(description="JSON string of expected extraction")],
    expected_line_items: Annotated[str, Form(description="JSON array of expected line items")] = "[]",
    session: Annotated[AsyncSession, Depends(get_session)] = None,
    _admin: Annotated[None, Depends(require_admin)] = None,
) -> GroundTruthRead:
    """Upload a labeled invoice with its expected extraction for eval."""
    import json

    settings = get_settings()
    content = await file.read()
    checksum = hashlib.sha256(content).hexdigest()

    repo = GroundTruthRepository(session)
    existing = await repo.get_by_checksum(checksum)
    if existing:
        raise ConflictError(f"Ground truth with this checksum already exists: {existing.label}")

    public_id = uuid.uuid4()
    storage_key = f"ground-truth/{public_id}/{file.filename or 'upload'}"
    upload_file(settings.minio_bucket, storage_key, content, file.content_type or "application/pdf")

    gt = GroundTruth(
        label=label,
        storage_key=storage_key,
        checksum_sha256=checksum,
        expected_fields=json.loads(expected_fields),
        expected_line_items=json.loads(expected_line_items),
    )
    gt = await repo.create(gt)
    return GroundTruthRead.model_validate(gt)


@router.get("/ground-truths", response_model=PaginatedResponse[GroundTruthRead])
async def list_ground_truths(
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
    offset: int = 0,
    limit: int = 20,
) -> PaginatedResponse[GroundTruthRead]:
    repo = GroundTruthRepository(session)
    items, total = await repo.list_all(offset=offset, limit=limit)
    return PaginatedResponse(
        items=[GroundTruthRead.model_validate(gt) for gt in items],
        total=total,
        offset=offset,
        limit=limit,
    )


# ── Eval Runs ────────────────────────────────────────────────────────


@router.post("/evaluate", status_code=202, response_model=EvalRunSummary)
async def start_eval_run(
    data: EvalRunCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> EvalRunSummary:
    """Start an async evaluation run against the ground truth dataset."""
    gt_repo = GroundTruthRepository(session)
    total = await gt_repo.count()
    if total == 0:
        raise NotFoundError("No ground truth samples found. Upload some first.")

    eval_run = EvalRun(
        name=data.name,
        provider=data.provider,
        model=data.model,
        status="pending",
        total_samples=total,
    )
    repo = EvalRunRepository(session)
    eval_run = await repo.create(eval_run)

    from extracto.worker.tasks.run_eval import run_eval_task

    run_eval_task.delay(eval_run_id=eval_run.id)

    return EvalRunSummary.model_validate(eval_run)


@router.get("/evaluate", response_model=PaginatedResponse[EvalRunSummary])
async def list_eval_runs(
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
    offset: int = 0,
    limit: int = 20,
) -> PaginatedResponse[EvalRunSummary]:
    repo = EvalRunRepository(session)
    items, total = await repo.list_all(offset=offset, limit=limit)
    return PaginatedResponse(
        items=[EvalRunSummary.model_validate(r) for r in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/evaluate/{run_id}", response_model=EvalRunRead)
async def get_eval_run(
    run_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> EvalRunRead:
    repo = EvalRunRepository(session)
    run = await repo.get_by_public_id(run_id)
    if run is None:
        raise NotFoundError(f"Eval run '{run_id}' not found")
    return EvalRunRead.model_validate(run)


@router.get("/evaluate/{run_id}/results", response_model=list[EvalResultRead])
async def get_eval_results(
    run_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _admin: Annotated[None, Depends(require_admin)],
) -> list[EvalResultRead]:
    repo = EvalRunRepository(session)
    run = await repo.get_by_public_id(run_id)
    if run is None:
        raise NotFoundError(f"Eval run '{run_id}' not found")
    return [EvalResultRead.model_validate(r) for r in run.results]
