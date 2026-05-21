"""Unit tests for Pydantic schema validation."""

import pytest
from pydantic import ValidationError

from extracto.schemas.extraction import ExtractionCreate, InvoiceData, LineItemData
from extracto.schemas.evaluation import EvalRunCreate, GroundTruthCreate


class TestInvoiceData:
    def test_all_optional(self):
        data = InvoiceData()
        assert data.vendor_name is None
        assert data.total_amount is None
        assert data.line_items == []

    def test_full_invoice(self):
        data = InvoiceData(
            vendor_name="Acme Corp",
            invoice_number="INV-001",
            invoice_date="2024-01-15",
            currency="USD",
            total_amount=1500.00,
            line_items=[
                LineItemData(description="Widget", quantity=10, unit_price=150.0, amount=1500.0)
            ],
            field_confidences={"vendor_name": 0.95, "total_amount": 0.99},
        )
        assert data.vendor_name == "Acme Corp"
        assert len(data.line_items) == 1
        assert data.field_confidences["vendor_name"] == 0.95


class TestLineItemData:
    def test_minimal(self):
        li = LineItemData(description="Service fee")
        assert li.quantity is None
        assert li.amount is None

    def test_full(self):
        li = LineItemData(
            description="Consulting", quantity=8, unit_price=200, amount=1600
        )
        assert li.amount == 1600


class TestEvalRunCreate:
    def test_defaults(self):
        run = EvalRunCreate(name="test-run")
        assert run.provider == "anthropic"
        assert run.model == "claude-sonnet-4-20250514"

    def test_custom(self):
        run = EvalRunCreate(name="gpt-test", provider="openai", model="gpt-4o")
        assert run.provider == "openai"

    def test_empty_name_rejected(self):
        with pytest.raises(ValidationError):
            EvalRunCreate(name="")


class TestGroundTruthCreate:
    def test_valid(self):
        gt = GroundTruthCreate(
            label="invoice_001",
            expected_fields={"vendor_name": "Acme", "total_amount": 100.0},
        )
        assert gt.label == "invoice_001"
        assert gt.expected_line_items == []

    def test_empty_label_rejected(self):
        with pytest.raises(ValidationError):
            GroundTruthCreate(label="", expected_fields={})
