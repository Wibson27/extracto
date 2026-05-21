"""Extraction schemas — the structured output that the LLM produces.

``InvoiceData`` is both:
1. The Pydantic model passed to ``instructor`` so the LLM returns structured JSON
2. The response schema for the API so the client gets typed data

This dual-use is intentional — one schema, zero translation layer.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from extracto.schemas.common import OrmBase


# ── LLM extraction target schema ────────────────────────────────────


class LineItemData(BaseModel):
    """Single line item on an invoice."""

    description: str
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None


class InvoiceData(BaseModel):
    """Structured invoice data — the LLM extraction target.

    This is the Pydantic model that ``instructor`` uses to constrain
    the LLM output. Every field is optional because not all invoices
    contain every field.
    """

    vendor_name: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = Field(None, description="ISO format preferred: YYYY-MM-DD")
    due_date: str | None = Field(None, description="ISO format preferred: YYYY-MM-DD")
    currency: str | None = Field(None, description="ISO 4217 code: USD, EUR, IDR, etc.")
    subtotal: float | None = None
    tax_amount: float | None = None
    total_amount: float | None = None
    payment_terms: str | None = None
    vendor_address: str | None = None
    buyer_name: str | None = None
    buyer_address: str | None = None
    line_items: list[LineItemData] = Field(default_factory=list)
    field_confidences: dict[str, float] = Field(
        default_factory=dict,
        description="Per-field confidence score (0.0-1.0). Include for every extracted field.",
    )


# ── API request/response schemas ────────────────────────────────────


class ExtractionCreate(BaseModel):
    """Optional params sent alongside file upload."""

    provider: str | None = Field(None, description="LLM provider: 'anthropic' or 'openai'")
    model: str | None = Field(None, description="Model override, e.g. 'gpt-4o'")


class LineItemRead(OrmBase):
    line_index: int
    description: str
    quantity: float | None
    unit_price: float | None
    amount: float | None


class ExtractionRead(OrmBase):
    """Full extraction result returned by the API."""

    public_id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int
    status: str
    error_message: str | None

    # Extracted fields
    vendor_name: str | None
    invoice_number: str | None
    invoice_date: str | None
    due_date: str | None
    currency: str | None
    subtotal: float | None
    tax_amount: float | None
    total_amount: float | None
    payment_terms: str | None
    vendor_address: str | None
    buyer_name: str | None
    buyer_address: str | None
    field_confidences: dict

    # LLM metadata
    provider: str | None
    model: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: float | None

    # Line items
    line_items: list[LineItemRead]

    created_at: datetime
    updated_at: datetime


class ExtractionSummary(OrmBase):
    """Compact view for list endpoints."""

    public_id: uuid.UUID
    original_filename: str
    status: str
    vendor_name: str | None
    total_amount: float | None
    provider: str | None
    model: str | None
    latency_ms: float | None
    created_at: datetime
