"""LLM extraction pipeline — provider-agnostic structured output.

The pipeline:
1. OCR / text extraction (PDF → plain text)
2. LLM call via ``instructor`` (text → InvoiceData Pydantic model)
3. Persist structured result + metadata (tokens, latency, cost)
"""

from extracto.services.extraction.text_extractor import extract_text

__all__ = ["get_provider", "extract_text"]


def __getattr__(name: str):
    if name == "get_provider":
        from extracto.services.extraction.providers import get_provider

        return get_provider
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
