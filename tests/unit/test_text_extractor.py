"""Unit tests for text extraction — MIME validation and plaintext path.

Heavy dependencies (fitz, pytesseract, Pillow) are NOT required here.
We test the pure-logic paths: MIME dispatch and text passthrough.
PDF/image paths are tested in integration with Docker where those libs exist.
"""

import pytest

from extracto.core.exceptions import UnsupportedFileType
from extracto.services.extraction.text_extractor import SUPPORTED_MIME_TYPES, extract_text


class TestMimeValidation:
    def test_supported_types(self):
        expected = {"application/pdf", "image/png", "image/jpeg", "image/tiff", "text/plain"}
        assert SUPPORTED_MIME_TYPES == expected

    def test_unsupported_type_raises(self):
        with pytest.raises(UnsupportedFileType, match="application/zip"):
            extract_text(b"fake", "application/zip")

    def test_word_doc_unsupported(self):
        with pytest.raises(UnsupportedFileType):
            extract_text(b"fake", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")

    def test_html_unsupported(self):
        with pytest.raises(UnsupportedFileType):
            extract_text(b"fake", "text/html")


class TestPlainTextExtraction:
    def test_utf8_passthrough(self):
        content = "Invoice #001\nTotal: $150.00\n".encode("utf-8")
        result = extract_text(content, "text/plain")
        assert result == "Invoice #001\nTotal: $150.00\n"

    def test_unicode_content(self):
        content = "Faktur #001 — Rp 1.500.000".encode("utf-8")
        result = extract_text(content, "text/plain")
        assert "Rp 1.500.000" in result

    def test_empty_file(self):
        result = extract_text(b"", "text/plain")
        assert result == ""

    def test_invalid_bytes_replaced(self):
        # Invalid UTF-8 byte sequence — should replace, not crash
        content = b"Price: \xff\xfe 100"
        result = extract_text(content, "text/plain")
        assert "Price:" in result
        assert "100" in result
