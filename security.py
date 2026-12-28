"""Small security helpers: PIN hashing and session-token hashing.

No external dependencies — PBKDF2-HMAC-SHA256 from the standard library.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

PIN_ITERATIONS = 150_000
_PIN_PREFIX = "pbkdf2_sha256"
TOKEN_BYTES = 32


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def from_iso(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def hash_pin(pin: str) -> str:
    """Return ``pbkdf2_sha256$iterations$salt$hash`` for a 4-digit PIN."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", str(pin).encode("utf-8"), bytes.fromhex(salt), PIN_ITERATIONS)
    return f"{_PIN_PREFIX}${PIN_ITERATIONS}${salt}${digest.hex()}"


def verify_pin(pin: str, stored: str | None) -> bool:
    """Constant-time check of ``pin`` against a stored hash."""
    if not stored:
        return False
    try:
        prefix, iterations, salt_hex, hash_hex = stored.split("$", 3)
        if prefix != _PIN_PREFIX:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", str(pin).encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def session_expiry(days: int = 30) -> str:
    return to_iso(utcnow() + timedelta(days=max(1, int(days))))
