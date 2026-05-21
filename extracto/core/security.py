"""API key generation, hashing, and timing-safe comparison.

Key format: ex_ns_{32 hex chars}
"""

from __future__ import annotations

import hashlib
import hmac
import secrets


def generate_api_key() -> str:
    return f"ex_ns_{secrets.token_hex(16)}"


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def verify_api_key(candidate: str, stored_hash: str) -> bool:
    candidate_hash = hash_api_key(candidate)
    return hmac.compare_digest(candidate_hash, stored_hash)


def extract_prefix(key: str, length: int = 12) -> str:
    return key[:length]
