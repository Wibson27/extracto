"""Unit tests for exception hierarchy."""

from extracto.core.exceptions import (
    AuthenticationError,
    ConflictError,
    ExtractionError,
    ExtractoError,
    NotFoundError,
    ProviderNotConfigured,
    RateLimitExceeded,
    UnsupportedFileType,
)


class TestStatusCodes:
    def test_base(self):
        assert ExtractoError.status_code == 500

    def test_not_found(self):
        assert NotFoundError.status_code == 404

    def test_conflict(self):
        assert ConflictError.status_code == 409

    def test_unsupported(self):
        assert UnsupportedFileType.status_code == 422

    def test_rate_limit(self):
        assert RateLimitExceeded.status_code == 429

    def test_auth(self):
        assert AuthenticationError.status_code == 401

    def test_extraction_error(self):
        assert ExtractionError.status_code == 502

    def test_provider_not_configured(self):
        assert ProviderNotConfigured.status_code == 503

    def test_inheritance(self):
        assert issubclass(ExtractionError, ExtractoError)
        assert issubclass(ProviderNotConfigured, ExtractoError)
