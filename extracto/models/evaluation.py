"""Evaluation models — the thing that makes this portfolio project stand out.

``GroundTruth`` stores the correct extraction for a known invoice.
``EvalRun`` groups a batch of evaluations (e.g. "test anthropic vs openai").
``EvalResult`` stores per-extraction, per-field comparison metrics.

The eval suite computes:
- Per-field exact match accuracy
- Per-field fuzzy match (for strings like vendor names)
- Numeric field tolerance (within 1% for amounts)
- Overall precision, recall, F1
- Provider comparison (which LLM does better on which fields)
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from extracto.models.base import Base, TimestampMixin


class GroundTruth(TimestampMixin, Base):
    """Human-labeled correct extraction for a specific invoice file."""

    __tablename__ = "ground_truths"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), unique=True, nullable=False, default=uuid.uuid4
    )
    label: Mapped[str] = mapped_column(
        String(256), nullable=False
    )  # e.g. "invoice_001_acme"
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)

    # ── Expected values ──────────────────────────
    expected_fields: Mapped[dict] = mapped_column(JSONB, nullable=False)
    expected_line_items: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    def __repr__(self) -> str:
        return f"<GroundTruth label={self.label!r}>"


class EvalRun(TimestampMixin, Base):
    """A batch evaluation run — e.g. 'claude-sonnet vs gpt-4o on 50 invoices'."""

    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), unique=True, nullable=False, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )  # pending → running → completed → failed

    # ── Aggregate metrics ────────────────────────
    total_samples: Mapped[int] = mapped_column(Integer, default=0)
    completed_samples: Mapped[int] = mapped_column(Integer, default=0)
    accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    precision: Mapped[float | None] = mapped_column(Float, nullable=True)
    recall: Mapped[float | None] = mapped_column(Float, nullable=True)
    f1_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    field_metrics: Mapped[dict] = mapped_column(JSONB, default=dict)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Relationships ────────────────────────────
    results: Mapped[list[EvalResult]] = relationship(
        back_populates="eval_run", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<EvalRun name={self.name!r} f1={self.f1_score}>"


class EvalResult(Base):
    """Per-sample evaluation result within an eval run."""

    __tablename__ = "eval_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    eval_run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False
    )
    ground_truth_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ground_truths.id", ondelete="CASCADE"), nullable=False
    )
    extraction_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("extractions.id", ondelete="SET NULL"), nullable=True
    )

    # ── Per-field comparison ─────────────────────
    field_scores: Mapped[dict] = mapped_column(
        JSONB, nullable=False
    )  # {"vendor_name": {"match": true, "score": 1.0}, ...}
    line_items_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)

    # ── LLM cost for this sample ─────────────────
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # ── Relationships ────────────────────────────
    eval_run: Mapped[EvalRun] = relationship(back_populates="results")

    __table_args__ = (
        Index("ix_eval_results_run", "eval_run_id"),
        Index("ix_eval_results_gt", "ground_truth_id"),
    )

    def __repr__(self) -> str:
        return f"<EvalResult score={self.overall_score:.2f}>"
