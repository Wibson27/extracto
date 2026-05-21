"""Per-field scoring logic — exact match, fuzzy match, numeric tolerance.

Different field types need different comparison strategies:
- Strings (vendor_name, buyer_name): fuzzy match via SequenceMatcher
- Dates (invoice_date, due_date): exact match after normalization
- Numbers (total_amount, tax_amount): within percentage tolerance
- Currency codes: exact match (case-insensitive)
- Line items: order-independent F1 over matched descriptions
"""

from __future__ import annotations

from difflib import SequenceMatcher

import structlog

logger = structlog.get_logger()

# Fields and their comparison strategies
STRING_FIELDS = {
    "vendor_name",
    "vendor_address",
    "buyer_name",
    "buyer_address",
    "payment_terms",
}
DATE_FIELDS = {"invoice_date", "due_date"}
NUMERIC_FIELDS = {"subtotal", "tax_amount", "total_amount"}
EXACT_FIELDS = {"invoice_number", "currency"}

ALL_SCOREABLE_FIELDS = STRING_FIELDS | DATE_FIELDS | NUMERIC_FIELDS | EXACT_FIELDS

FUZZY_THRESHOLD = 0.85
NUMERIC_TOLERANCE = 0.01  # 1% tolerance


class FieldScorer:
    """Compute per-field match scores between extracted and expected data."""

    def score_fields(
        self, extracted: dict, expected: dict
    ) -> dict[str, dict]:
        """Compare extracted fields against ground truth.

        Returns a dict like:
        {
            "vendor_name": {"match": True, "score": 0.95, "strategy": "fuzzy"},
            "total_amount": {"match": True, "score": 1.0, "strategy": "numeric"},
            ...
        }
        """
        results: dict[str, dict] = {}

        for field in ALL_SCOREABLE_FIELDS:
            expected_val = expected.get(field)
            extracted_val = extracted.get(field)

            if expected_val is None:
                # Field not in ground truth — skip it
                continue

            if extracted_val is None:
                results[field] = {
                    "match": False,
                    "score": 0.0,
                    "strategy": "missing",
                    "expected": expected_val,
                    "extracted": None,
                }
                continue

            if field in STRING_FIELDS:
                score = self._fuzzy_score(str(extracted_val), str(expected_val))
                results[field] = {
                    "match": score >= FUZZY_THRESHOLD,
                    "score": round(score, 4),
                    "strategy": "fuzzy",
                }
            elif field in NUMERIC_FIELDS:
                score = self._numeric_score(extracted_val, expected_val)
                results[field] = {
                    "match": score >= 1.0 - NUMERIC_TOLERANCE,
                    "score": round(score, 4),
                    "strategy": "numeric",
                }
            elif field in DATE_FIELDS:
                score = self._date_score(str(extracted_val), str(expected_val))
                results[field] = {
                    "match": score == 1.0,
                    "score": score,
                    "strategy": "date",
                }
            else:
                # Exact match fields
                match = str(extracted_val).strip().lower() == str(expected_val).strip().lower()
                results[field] = {
                    "match": match,
                    "score": 1.0 if match else 0.0,
                    "strategy": "exact",
                }

        return results

    def score_line_items(
        self, extracted: list[dict], expected: list[dict]
    ) -> float:
        """F1 score for line items based on description matching.

        Each extracted line item is matched to the closest expected line
        item by description similarity. True positives are matches above
        the fuzzy threshold.
        """
        if not expected:
            return 1.0 if not extracted else 0.0
        if not extracted:
            return 0.0

        # Greedy matching: for each extracted, find best match in expected
        matched_expected: set[int] = set()
        true_positives = 0

        for ext in extracted:
            ext_desc = ext.get("description", "")
            best_score = 0.0
            best_idx = -1

            for i, exp in enumerate(expected):
                if i in matched_expected:
                    continue
                exp_desc = exp.get("description", "")
                score = self._fuzzy_score(ext_desc, exp_desc)
                if score > best_score:
                    best_score = score
                    best_idx = i

            if best_score >= FUZZY_THRESHOLD and best_idx >= 0:
                matched_expected.add(best_idx)
                true_positives += 1

        precision = true_positives / len(extracted) if extracted else 0.0
        recall = true_positives / len(expected) if expected else 0.0

        if precision + recall == 0:
            return 0.0
        return round(2 * precision * recall / (precision + recall), 4)

    def compute_overall_score(self, field_scores: dict[str, dict]) -> float:
        """Weighted average of all field scores."""
        if not field_scores:
            return 0.0
        total = sum(f["score"] for f in field_scores.values())
        return round(total / len(field_scores), 4)

    @staticmethod
    def _fuzzy_score(a: str, b: str) -> float:
        """Sequence-based string similarity (0.0 to 1.0)."""
        a_clean = a.strip().lower()
        b_clean = b.strip().lower()
        if a_clean == b_clean:
            return 1.0
        return SequenceMatcher(None, a_clean, b_clean).ratio()

    @staticmethod
    def _numeric_score(extracted: float | str, expected: float | str) -> float:
        """Score numeric fields — 1.0 if within tolerance, scaled otherwise."""
        try:
            ext_val = float(extracted)
            exp_val = float(expected)
        except (ValueError, TypeError):
            return 0.0

        if exp_val == 0:
            return 1.0 if ext_val == 0 else 0.0

        relative_error = abs(ext_val - exp_val) / abs(exp_val)
        if relative_error <= NUMERIC_TOLERANCE:
            return 1.0
        # Gradual falloff
        return max(0.0, 1.0 - relative_error)

    @staticmethod
    def _date_score(extracted: str, expected: str) -> float:
        """Exact match on normalized date strings."""
        # Strip whitespace and compare
        ext = extracted.strip().replace("/", "-")
        exp = expected.strip().replace("/", "-")
        return 1.0 if ext == exp else 0.0
