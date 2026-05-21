"""Unit tests for the evaluation scorer — the heart of the eval suite.

These are pure functions — no I/O, no LLM calls, no database.
"""

import pytest

from extracto.services.evaluation.scorer import FieldScorer


@pytest.fixture
def scorer():
    return FieldScorer()


class TestFuzzyScore:
    def test_exact_match(self, scorer):
        assert scorer._fuzzy_score("Acme Corp", "Acme Corp") == 1.0

    def test_case_insensitive(self, scorer):
        assert scorer._fuzzy_score("ACME CORP", "acme corp") == 1.0

    def test_similar_strings(self, scorer):
        score = scorer._fuzzy_score("Acme Corporation", "Acme Corp")
        assert score > 0.7

    def test_completely_different(self, scorer):
        score = scorer._fuzzy_score("Apple Inc", "Zebra Technologies")
        assert score < 0.3


class TestNumericScore:
    def test_exact(self, scorer):
        assert scorer._numeric_score(100.0, 100.0) == 1.0

    def test_within_tolerance(self, scorer):
        # 1% of 100 = 1.0, so 100.5 is within tolerance
        score = scorer._numeric_score(100.5, 100.0)
        assert score >= 0.99

    def test_outside_tolerance(self, scorer):
        # 10% off
        score = scorer._numeric_score(110.0, 100.0)
        assert score < 1.0

    def test_zero_expected(self, scorer):
        assert scorer._numeric_score(0.0, 0.0) == 1.0
        assert scorer._numeric_score(5.0, 0.0) == 0.0

    def test_string_values(self, scorer):
        assert scorer._numeric_score("100.00", "100.00") == 1.0

    def test_invalid_string(self, scorer):
        assert scorer._numeric_score("abc", "100") == 0.0


class TestDateScore:
    def test_exact(self, scorer):
        assert scorer._date_score("2024-01-15", "2024-01-15") == 1.0

    def test_different(self, scorer):
        assert scorer._date_score("2024-01-15", "2024-02-15") == 0.0

    def test_slash_normalization(self, scorer):
        assert scorer._date_score("2024/01/15", "2024-01-15") == 1.0


class TestScoreFields:
    def test_all_correct(self, scorer):
        extracted = {
            "vendor_name": "Acme Corp",
            "total_amount": 100.0,
            "invoice_number": "INV-001",
        }
        expected = {
            "vendor_name": "Acme Corp",
            "total_amount": 100.0,
            "invoice_number": "INV-001",
        }
        scores = scorer.score_fields(extracted, expected)
        assert all(s["match"] for s in scores.values())

    def test_missing_field(self, scorer):
        extracted = {"vendor_name": "Acme"}
        expected = {"vendor_name": "Acme", "total_amount": 100.0}
        scores = scorer.score_fields(extracted, expected)
        assert scores["vendor_name"]["match"] is True
        assert scores["total_amount"]["match"] is False
        assert scores["total_amount"]["strategy"] == "missing"

    def test_wrong_amount(self, scorer):
        extracted = {"total_amount": 200.0}
        expected = {"total_amount": 100.0}
        scores = scorer.score_fields(extracted, expected)
        assert scores["total_amount"]["match"] is False

    def test_skips_fields_not_in_ground_truth(self, scorer):
        extracted = {"vendor_name": "Acme", "currency": "USD"}
        expected = {"vendor_name": "Acme"}
        scores = scorer.score_fields(extracted, expected)
        assert "currency" not in scores

    def test_fuzzy_vendor_name(self, scorer):
        extracted = {"vendor_name": "Acme Corporation Inc."}
        expected = {"vendor_name": "Acme Corporation"}
        scores = scorer.score_fields(extracted, expected)
        # Should be close enough for fuzzy match
        assert scores["vendor_name"]["score"] > 0.8


class TestScoreLineItems:
    def test_exact_match(self, scorer):
        extracted = [{"description": "Widget A"}, {"description": "Widget B"}]
        expected = [{"description": "Widget A"}, {"description": "Widget B"}]
        assert scorer.score_line_items(extracted, expected) == 1.0

    def test_empty_both(self, scorer):
        assert scorer.score_line_items([], []) == 1.0

    def test_missing_all(self, scorer):
        assert scorer.score_line_items([], [{"description": "Widget"}]) == 0.0

    def test_extra_items(self, scorer):
        extracted = [
            {"description": "Widget A"},
            {"description": "Widget B"},
            {"description": "Widget C"},
        ]
        expected = [{"description": "Widget A"}]
        f1 = scorer.score_line_items(extracted, expected)
        # precision = 1/3, recall = 1/1 = 1.0, F1 = 2*(1/3*1)/(1/3+1) = 0.5
        assert 0.4 <= f1 <= 0.6

    def test_partial_match(self, scorer):
        extracted = [{"description": "Premium Widget Pack"}]
        expected = [{"description": "Premium Widget Package"}]
        f1 = scorer.score_line_items(extracted, expected)
        assert f1 > 0.8


class TestOverallScore:
    def test_all_perfect(self, scorer):
        field_scores = {
            "vendor_name": {"score": 1.0},
            "total_amount": {"score": 1.0},
        }
        assert scorer.compute_overall_score(field_scores) == 1.0

    def test_mixed(self, scorer):
        field_scores = {
            "vendor_name": {"score": 1.0},
            "total_amount": {"score": 0.0},
        }
        assert scorer.compute_overall_score(field_scores) == 0.5

    def test_empty(self, scorer):
        assert scorer.compute_overall_score({}) == 0.0
