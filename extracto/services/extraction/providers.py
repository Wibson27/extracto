"""LLM provider abstraction — Anthropic and OpenAI via ``instructor``.

``instructor`` patches the LLM client to return Pydantic models directly.
Under the hood it:
1. Appends a JSON schema to the system prompt (derived from InvoiceData)
2. Parses the LLM response into the Pydantic model
3. Validates and retries on schema violations

This means the LLM is constrained to return exactly the fields we defined
in ``InvoiceData`` — no post-processing, no regex, no JSON parsing code.
"""

from __future__ import annotations

import time
from typing import Protocol, runtime_checkable

import instructor
import structlog
from anthropic import Anthropic
from openai import OpenAI

from extracto.core.config import Settings, get_settings
from extracto.core.exceptions import ExtractionError, ProviderNotConfigured
from extracto.schemas.extraction import InvoiceData

logger = structlog.get_logger()

EXTRACTION_SYSTEM_PROMPT = """You are an expert invoice data extraction system.
Extract all structured data from the invoice text provided.

Rules:
- Extract every field that is present in the invoice.
- For dates, use ISO 8601 format (YYYY-MM-DD) when possible.
- For currency, use ISO 4217 codes (USD, EUR, IDR, etc.).
- For amounts, use numeric values without currency symbols.
- Include ALL line items found on the invoice.
- For each field you extract, provide a confidence score (0.0-1.0) in field_confidences.
- If a field is not present in the invoice, leave it as null.
- Do NOT hallucinate or guess values. Only extract what is explicitly stated."""


@runtime_checkable
class ExtractionProvider(Protocol):
    """Contract for any LLM extraction backend."""

    def extract(self, text: str) -> tuple[InvoiceData, dict]:
        """Extract structured invoice data from raw text.

        Returns (invoice_data, metadata) where metadata contains:
        - prompt_tokens: int
        - completion_tokens: int
        - latency_ms: float
        - provider: str
        - model: str
        """
        ...


class AnthropicProvider:
    """Invoice extraction via Claude (Anthropic) + instructor."""

    def __init__(self, model: str, settings: Settings) -> None:
        if not settings.anthropic_api_key:
            raise ProviderNotConfigured("Anthropic API key not configured")
        self._raw_client = Anthropic(api_key=settings.anthropic_api_key)
        self._client = instructor.from_anthropic(self._raw_client)
        self._model = model
        self._settings = settings

    def extract(self, text: str) -> tuple[InvoiceData, dict]:
        start = time.perf_counter()

        try:
            result, completion = self._client.messages.create_with_completion(
                model=self._model,
                max_tokens=4096,
                temperature=self._settings.llm_temperature,
                max_retries=self._settings.llm_max_retries,
                messages=[{"role": "user", "content": f"Extract invoice data:\n\n{text}"}],
                system=EXTRACTION_SYSTEM_PROMPT,
                response_model=InvoiceData,
            )
        except Exception as exc:
            raise ExtractionError(f"Anthropic extraction failed: {exc}") from exc

        latency_ms = (time.perf_counter() - start) * 1000

        metadata = {
            "provider": "anthropic",
            "model": self._model,
            "prompt_tokens": completion.usage.input_tokens,
            "completion_tokens": completion.usage.output_tokens,
            "latency_ms": round(latency_ms, 2),
        }

        logger.info(
            "extraction_complete",
            provider="anthropic",
            model=self._model,
            latency_ms=metadata["latency_ms"],
            tokens=metadata["prompt_tokens"] + metadata["completion_tokens"],
        )

        return result, metadata


class OpenAIProvider:
    """Invoice extraction via OpenAI GPT + instructor."""

    def __init__(self, model: str, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise ProviderNotConfigured("OpenAI API key not configured")
        self._raw_client = OpenAI(api_key=settings.openai_api_key)
        self._client = instructor.from_openai(self._raw_client)
        self._model = model
        self._settings = settings

    def extract(self, text: str) -> tuple[InvoiceData, dict]:
        start = time.perf_counter()

        try:
            result, completion = self._client.chat.completions.create_with_completion(
                model=self._model,
                temperature=self._settings.llm_temperature,
                max_retries=self._settings.llm_max_retries,
                messages=[
                    {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                    {"role": "user", "content": f"Extract invoice data:\n\n{text}"},
                ],
                response_model=InvoiceData,
            )
        except Exception as exc:
            raise ExtractionError(f"OpenAI extraction failed: {exc}") from exc

        latency_ms = (time.perf_counter() - start) * 1000

        metadata = {
            "provider": "openai",
            "model": self._model,
            "prompt_tokens": completion.usage.prompt_tokens,
            "completion_tokens": completion.usage.completion_tokens,
            "latency_ms": round(latency_ms, 2),
        }

        logger.info(
            "extraction_complete",
            provider="openai",
            model=self._model,
            latency_ms=metadata["latency_ms"],
            tokens=metadata["prompt_tokens"] + metadata["completion_tokens"],
        )

        return result, metadata


_PROVIDERS = {
    "anthropic": AnthropicProvider,
    "openai": OpenAIProvider,
}


def get_provider(
    provider_name: str | None = None, model: str | None = None
) -> ExtractionProvider:
    """Factory — return the requested provider with the given model."""
    settings = get_settings()
    provider_name = provider_name or settings.default_provider
    model = model or settings.default_model

    cls = _PROVIDERS.get(provider_name)
    if cls is None:
        raise ProviderNotConfigured(
            f"Unknown provider: {provider_name}. Available: {list(_PROVIDERS.keys())}"
        )

    return cls(model=model, settings=settings)
