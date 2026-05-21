"""Unit tests for API key security functions."""

from extracto.core.security import (
    extract_prefix,
    generate_api_key,
    hash_api_key,
    verify_api_key,
)


class TestApiKey:
    def test_format(self):
        key = generate_api_key()
        assert key.startswith("ex_ns_")
        assert len(key) == 38

    def test_uniqueness(self):
        keys = {generate_api_key() for _ in range(100)}
        assert len(keys) == 100

    def test_hash_deterministic(self):
        key = "ex_ns_abc123"
        assert hash_api_key(key) == hash_api_key(key)

    def test_verify_correct(self):
        key = generate_api_key()
        h = hash_api_key(key)
        assert verify_api_key(key, h) is True

    def test_verify_wrong(self):
        h = hash_api_key("ex_ns_real")
        assert verify_api_key("ex_ns_fake", h) is False

    def test_prefix(self):
        key = "ex_ns_abcdef1234567890"
        assert extract_prefix(key) == "ex_ns_abcdef"
