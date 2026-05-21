"""Domain exception hierarchy.

Each exception carries a ``status_code`` for direct HTTP translation.
"""

from __future__ import annotations


class ExtractoError(Exception):
    """Base for all domain exceptions."""

    status_code: int = 500


class NotFoundError(ExtractoError):
    status_code = 404


class ConflictError(ExtractoError):
    status_code = 409


class ValidationError(ExtractoError):
    status_code = 422


class UnsupportedFileType(ExtractoError):
    status_code = 422


class RateLimitExceeded(ExtractoError):
    status_code = 429


class AuthenticationError(ExtractoError):
    status_code = 401


class ExtractionError(ExtractoError):
    """LLM extraction failed after all retries."""

    status_code = 502


class ProviderNotConfigured(ExtractoError):
    """Requested LLM provider has no API key configured."""

    status_code = 503
