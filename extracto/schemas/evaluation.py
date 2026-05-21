"""Evaluation schemas — ground truth, eval runs, and per-field metrics.

The eval suite answers: "How accurate is this LLM at extracting invoices?"
with quantified, per-field metrics — not vibes.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from extracto.schemas.common import OrmBase
from extracto.schemas.extraction import LineItemData


# ── Ground Truth ─────────────────────────────────────────────────────


class GroundTruthCreate(BaseModel):
    """Upload a labeled invoice for the eval dataset."""

    label: str = Field(..., min_length=1, max_length=256)
    expected_fields: dict = Field(
        ...,
        description="Expected extraction: {vendor_name, invoice_number, total_amount, ...}",
    )
    expected_line_items: list[LineItemData] = Field(default_factory=list)


class GroundTruthRead(OrmBase):
    public_id: uuid.UUID
    label: str
    checksum_sha256: str
    expected_fields: dict
    expected_line_items: list
    created_at: datetime
    updated_at: datetime


# ── Eval Run ─────────────────────────────────────────────────────────


class EvalRunCreate(BaseModel):
    """Start a new evaluation run against the ground truth dataset."""

    name: str = Field(..., min_length=1, max_length=256)
    provider: str = Field(default="anthropic")
    model: str = Field(default="claude-sonnet-4-20250514")


class FieldMetric(BaseModel):
    """Accuracy metric for a single field across all samples."""

    field_name: str
    total: int
    correct: int
    accuracy: float
    avg_score: float


class EvalRunRead(OrmBase):
    """Full eval run result with aggregate metrics."""

    public_id: uuid.UUID
    name: str
    provider: str
    model: str
    status: str
    total_samples: int
    completed_samples: int
    accuracy: float | None
    precision: float | None
    recall: float | None
    f1_score: float | None
    avg_latency_ms: float | None
    total_cost_usd: float | None
    field_metrics: dict
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class EvalRunSummary(OrmBase):
    """Compact view for listing eval runs."""

    public_id: uuid.UUID
    name: str
    provider: str
    model: str
    status: str
    f1_score: float | None
    accuracy: float | None
    total_samples: int
    avg_latency_ms: float | None
    created_at: datetime


class EvalResultRead(OrmBase):
    """Per-sample evaluation result."""

    ground_truth_id: int
    extraction_id: int | None
    field_scores: dict
    line_items_score: float | None
    overall_score: float
    latency_ms: float | None
    error_message: str | None
    created_at: datetime
