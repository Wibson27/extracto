"""Celery task — extract structured data from an uploaded invoice.

Pipeline:
1. Download file from MinIO
2. Extract text (PDF/image OCR)
3. LLM extraction via instructor
4. Persist results
"""

from __future__ import annotations

from datetime import datetime, timezone

import structlog
from sqlalchemy import update

from extracto.core.config import get_settings
from extracto.core.db import sync_session_ctx
from extracto.core.storage import download_file
from extracto.models.extraction import Extraction, LineItem
from extracto.services.extraction.providers import get_provider
from extracto.services.extraction.text_extractor import extract_text
from extracto.worker.celery_app import celery_app

logger = structlog.get_logger()


@celery_app.task(
    name="extracto.worker.tasks.extract",
    bind=True,
    max_retries=2,
    default_retry_delay=15,
)
def extract_invoice_task(
    self,
    *,
    extraction_id: int,
    storage_key: str,
    mime_type: str,
    provider_name: str | None = None,
    model_name: str | None = None,
) -> dict:
    """Process a single invoice extraction."""
    settings = get_settings()
    log = logger.bind(extraction_id=extraction_id)
    log.info("extraction_start")

    try:
        # 1. Download from MinIO
        file_bytes = download_file(settings.minio_bucket, storage_key)

        # 2. Extract text
        raw_text = extract_text(file_bytes, mime_type)
        if not raw_text.strip():
            _mark_failed(extraction_id, "No text could be extracted from the file")
            return {"status": "failed", "reason": "empty_text"}

        # 3. Mark as processing
        with sync_session_ctx(settings) as session:
            session.execute(
                update(Extraction)
                .where(Extraction.id == extraction_id)
                .values(
                    status="processing",
                    raw_text=raw_text,
                    processing_started_at=datetime.now(timezone.utc),
                )
            )

        # 4. LLM extraction
        provider = get_provider(provider_name, model_name)
        invoice_data, metadata = provider.extract(raw_text)

        # 5. Persist results
        with sync_session_ctx(settings) as session:
            session.execute(
                update(Extraction)
                .where(Extraction.id == extraction_id)
                .values(
                    status="completed",
                    vendor_name=invoice_data.vendor_name,
                    invoice_number=invoice_data.invoice_number,
                    invoice_date=invoice_data.invoice_date,
                    due_date=invoice_data.due_date,
                    currency=invoice_data.currency,
                    subtotal=invoice_data.subtotal,
                    tax_amount=invoice_data.tax_amount,
                    total_amount=invoice_data.total_amount,
                    payment_terms=invoice_data.payment_terms,
                    vendor_address=invoice_data.vendor_address,
                    buyer_name=invoice_data.buyer_name,
                    buyer_address=invoice_data.buyer_address,
                    field_confidences=invoice_data.field_confidences,
                    provider=metadata["provider"],
                    model=metadata["model"],
                    prompt_tokens=metadata["prompt_tokens"],
                    completion_tokens=metadata["completion_tokens"],
                    latency_ms=metadata["latency_ms"],
                    processing_completed_at=datetime.now(timezone.utc),
                )
            )

            # Add line items
            for i, li in enumerate(invoice_data.line_items):
                session.add(
                    LineItem(
                        extraction_id=extraction_id,
                        line_index=i,
                        description=li.description,
                        quantity=li.quantity,
                        unit_price=li.unit_price,
                        amount=li.amount,
                    )
                )

        log.info("extraction_complete", latency_ms=metadata["latency_ms"])
        return {"status": "completed", "latency_ms": metadata["latency_ms"]}

    except Exception as exc:
        log.error("extraction_failed", error=str(exc))
        _mark_failed(extraction_id, str(exc))
        raise self.retry(exc=exc)


def _mark_failed(extraction_id: int, error: str) -> None:
    settings = get_settings()
    with sync_session_ctx(settings) as session:
        session.execute(
            update(Extraction)
            .where(Extraction.id == extraction_id)
            .values(status="failed", error_message=error[:2048])
        )
