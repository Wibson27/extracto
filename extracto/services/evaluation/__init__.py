"""Evaluation suite — per-field accuracy scoring.

This is what 78% of AI portfolios are missing. Instead of saying
"it works pretty well," we can say:

  vendor_name:    96% accuracy (fuzzy match, threshold 0.85)
  total_amount:   99% accuracy (within 1% tolerance)
  invoice_date:   91% accuracy (exact match)
  line_items:     88% F1 score

Quantified. Per-field. Across N samples. Reproducible.
"""

from extracto.services.evaluation.scorer import FieldScorer

__all__ = ["FieldScorer", "EvalRunner"]


def __getattr__(name: str):
    if name == "EvalRunner":
        from extracto.services.evaluation.runner import EvalRunner

        return EvalRunner
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
