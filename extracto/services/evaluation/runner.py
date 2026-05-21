"""Evaluation runner — orchestrates extraction against ground truth dataset.

The runner:
1. Loads all ground truth samples
2. For each sample: download file → extract text → LLM extract → score
3. Aggregates per-field and overall metrics
4. Persists results for comparison across providers/models
"""

from __future__ import annotations

from datetime import datetime, timezone

import structlog
from sqlalchemy.orm import Session

from extracto.core.config import get_settings
from extracto.core.storage import download_file
from extracto.models.evaluation import EvalResult, EvalRun, GroundTruth
from extracto.models.extraction import Extraction, LineItem
from extracto.services.evaluation.scorer import ALL_SCOREABLE_FIELDS, FieldScorer
from extracto.services.extraction.providers import get_provider
from extracto.services.extraction.text_extractor import extract_text

logger = structlog.get_logger()


class EvalRunner:
    """Run extraction on every ground truth sample and score the results."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._scorer = FieldScorer()

    def run(self, eval_run: EvalRun) -> EvalRun:
        """Execute the full eval run (synchronous — called from Celery)."""
        settings = get_settings()
        log = logger.bind(eval_run_id=eval_run.id, model=eval_run.model)

        eval_run.status = "running"
        eval_run.started_at = datetime.now(timezone.utc)
        self._session.flush()

        # Load all ground truth samples
        ground_truths = self._session.query(GroundTruth).all()
        eval_run.total_samples = len(ground_truths)
        self._session.flush()

        if not ground_truths:
            eval_run.status = "failed"
            eval_run.error_message = "No ground truth samples found"
            return eval_run

        provider = get_provider(eval_run.provider, eval_run.model)

        all_field_scores: dict[str, list[float]] = {f: [] for f in ALL_SCOREABLE_FIELDS}
        all_overall_scores: list[float] = []
        all_latencies: list[float] = []
        total_prompt_tokens = 0
        total_completion_tokens = 0

        for gt in ground_truths:
            log_sample = log.bind(ground_truth_id=gt.id, label=gt.label)

            try:
                # 1. Download the original file
                file_bytes = download_file(settings.minio_bucket, gt.storage_key)

                # 2. Extract text
                # Determine mime type from storage key extension
                mime_type = _guess_mime_type(gt.storage_key)
                raw_text = extract_text(file_bytes, mime_type)

                # 3. LLM extraction
                invoice_data, metadata = provider.extract(raw_text)

                # 4. Persist the extraction
                extraction = Extraction(
                    original_filename=gt.label,
                    mime_type=mime_type,
                    file_size_bytes=len(file_bytes),
                    storage_key=gt.storage_key,
                    checksum_sha256=gt.checksum_sha256,
                    status="completed",
                    raw_text=raw_text,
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
                    processing_started_at=datetime.now(timezone.utc),
                    processing_completed_at=datetime.now(timezone.utc),
                )
                self._session.add(extraction)
                self._session.flush()

                # Add line items
                for i, li in enumerate(invoice_data.line_items):
                    self._session.add(
                        LineItem(
                            extraction_id=extraction.id,
                            line_index=i,
                            description=li.description,
                            quantity=li.quantity,
                            unit_price=li.unit_price,
                            amount=li.amount,
                        )
                    )
                self._session.flush()

                # 5. Score against ground truth
                extracted_dict = invoice_data.model_dump(
                    exclude={"line_items", "field_confidences"}
                )
                field_scores = self._scorer.score_fields(
                    extracted_dict, gt.expected_fields
                )

                line_items_score = self._scorer.score_line_items(
                    [li.model_dump() for li in invoice_data.line_items],
                    gt.expected_line_items,
                )

                overall_score = self._scorer.compute_overall_score(field_scores)

                # 6. Persist eval result
                eval_result = EvalResult(
                    eval_run_id=eval_run.id,
                    ground_truth_id=gt.id,
                    extraction_id=extraction.id,
                    field_scores=field_scores,
                    line_items_score=line_items_score,
                    overall_score=overall_score,
                    latency_ms=metadata["latency_ms"],
                    prompt_tokens=metadata["prompt_tokens"],
                    completion_tokens=metadata["completion_tokens"],
                )
                self._session.add(eval_result)

                # Accumulate metrics
                for field, score_data in field_scores.items():
                    all_field_scores[field].append(score_data["score"])
                all_overall_scores.append(overall_score)
                all_latencies.append(metadata["latency_ms"])
                total_prompt_tokens += metadata["prompt_tokens"]
                total_completion_tokens += metadata["completion_tokens"]

                eval_run.completed_samples += 1
                self._session.flush()

                log_sample.info("eval_sample_complete", score=overall_score)

            except Exception as exc:
                log_sample.error("eval_sample_failed", error=str(exc))
                eval_result = EvalResult(
                    eval_run_id=eval_run.id,
                    ground_truth_id=gt.id,
                    extraction_id=None,
                    field_scores={},
                    line_items_score=None,
                    overall_score=0.0,
                    error_message=str(exc)[:1024],
                )
                self._session.add(eval_result)
                eval_run.completed_samples += 1
                self._session.flush()

        # ── Compute aggregate metrics ────────────────────────────────
        if all_overall_scores:
            eval_run.accuracy = round(
                sum(1 for s in all_overall_scores if s >= 0.8) / len(all_overall_scores),
                4,
            )
            # Precision: of extracted fields, how many were correct
            # Recall: of expected fields, how many were extracted
            all_matches = []
            all_expected_count = 0
            all_extracted_count = 0
            for result in self._session.query(EvalResult).filter_by(eval_run_id=eval_run.id):
                for field, data in result.field_scores.items():
                    all_extracted_count += 1
                    all_expected_count += 1
                    if data.get("match"):
                        all_matches.append(1)

            tp = len(all_matches)
            precision = tp / all_extracted_count if all_extracted_count else 0.0
            recall = tp / all_expected_count if all_expected_count else 0.0
            f1 = (
                2 * precision * recall / (precision + recall)
                if (precision + recall) > 0
                else 0.0
            )

            eval_run.precision = round(precision, 4)
            eval_run.recall = round(recall, 4)
            eval_run.f1_score = round(f1, 4)
            eval_run.avg_latency_ms = round(
                sum(all_latencies) / len(all_latencies), 2
            )

            # Per-field metrics
            field_metrics = {}
            for field, scores in all_field_scores.items():
                if scores:
                    correct = sum(1 for s in scores if s >= 0.85)
                    field_metrics[field] = {
                        "total": len(scores),
                        "correct": correct,
                        "accuracy": round(correct / len(scores), 4),
                        "avg_score": round(sum(scores) / len(scores), 4),
                    }
            eval_run.field_metrics = field_metrics

        eval_run.status = "completed"
        eval_run.completed_at = datetime.now(timezone.utc)

        log.info(
            "eval_run_complete",
            f1=eval_run.f1_score,
            accuracy=eval_run.accuracy,
            samples=eval_run.completed_samples,
        )

        return eval_run


def _guess_mime_type(storage_key: str) -> str:
    """Guess MIME type from file extension in the storage key."""
    key_lower = storage_key.lower()
    if key_lower.endswith(".pdf"):
        return "application/pdf"
    elif key_lower.endswith(".png"):
        return "image/png"
    elif key_lower.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    elif key_lower.endswith(".tiff"):
        return "image/tiff"
    return "text/plain"
