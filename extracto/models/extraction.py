"""Extraction models — the core domain.

An ``Extraction`` is one invoice processing run. It stores:
- The uploaded file reference (MinIO object key)
- Raw OCR text
- Structured extracted fields (vendor, date, total, etc.)
- Per-field confidence scores from the LLM
- Which provider/model was used
- Token usage and latency for cost tracking

``LineItem`` stores individual line items from the invoice
(description, quantity, unit_price, amount).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from extracto.models.base import Base, TimestampMixin


class Extraction(TimestampMixin, Base):
    __tablename__ = "extractions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), unique=True, nullable=False, default=uuid.uuid4
    )

    # ── Source file ──────────────────────────────
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)

    # ── Processing state ─────────────────────────
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )  # pending → processing → completed → failed
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Extracted fields ─────────────────────────
    vendor_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    invoice_number: Mapped[str | None] = mapped_column(String(256), nullable=True)
    invoice_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    due_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    subtotal: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    tax_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    total_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    payment_terms: Mapped[str | None] = mapped_column(String(256), nullable=True)
    vendor_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    buyer_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    buyer_address: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Confidence scores (0.0–1.0 per field) ────
    field_confidences: Mapped[dict] = mapped_column(JSONB, default=dict)

    # ── LLM metadata ────────────────────────────
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    processing_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Relationships ────────────────────────────
    line_items: Mapped[list[LineItem]] = relationship(
        back_populates="extraction", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_extractions_status", "status"),
        Index("ix_extractions_checksum", "checksum_sha256"),
    )

    def __repr__(self) -> str:
        return f"<Extraction file={self.original_filename!r} status={self.status!r}>"


class LineItem(Base):
    __tablename__ = "line_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    extraction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("extractions.id", ondelete="CASCADE"), nullable=False
    )
    line_index: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[float | None] = mapped_column(Numeric(12, 4), nullable=True)
    unit_price: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # ── Relationships ────────────────────────────
    extraction: Mapped[Extraction] = relationship(back_populates="line_items")

    __table_args__ = (Index("ix_line_items_extraction", "extraction_id"),)

    def __repr__(self) -> str:
        return f"<LineItem idx={self.line_index} desc={self.description[:30]!r}>"
