"""Password hashing (Argon2id) and session-token utilities.

Argon2id parameters (library defaults as of argon2-cffi 23.x):
  time_cost=3, memory_cost=65536 KiB (64 MiB), parallelism=4
These are intentionally conservative to work on small free-tier hosts (512 MiB RAM).
The hash includes the parameters, so needs_rehash() upgrades old hashes automatically
when you bump them later.

Raw session tokens are NEVER stored — only their sha256 hex digest.
Passwords and hashes are NEVER logged or returned to callers.
"""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHash as InvalidHashError

from app.constants import PASSWORD_MAX_LENGTH

# ---------------------------------------------------------------------------
# Argon2id hasher — library defaults
# ---------------------------------------------------------------------------
_ph = PasswordHasher()

# Pre-computed dummy hash used to equalise timing on unknown-email login.
# Computed once at import time; never returned or logged.
_DUMMY_HASH: str = _ph.hash("dummy-equalise-timing-matinee-2024!")


def hash_password(plain: str) -> str:
    """Hash a plain-text password with Argon2id. Raises ValueError if too long."""
    if len(plain) > PASSWORD_MAX_LENGTH:
        raise ValueError(f"Password exceeds {PASSWORD_MAX_LENGTH} characters")
    return _ph.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Return True if plain matches hashed. Silently returns False on any mismatch."""
    try:
        return _ph.verify(hashed, plain)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(hashed: str) -> bool:
    """Return True when the stored hash was produced with outdated parameters."""
    return _ph.check_needs_rehash(hashed)


def verify_dummy() -> None:
    """Run a full Argon2 verify against the pre-computed dummy hash.

    Call this on the login path when an email is not found, so the response
    time is indistinguishable from a valid-email / wrong-password attempt.
    """
    try:
        _ph.verify(_DUMMY_HASH, "wrong-password-equalise-timing")
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        pass  # expected — the point is to spend the CPU time, not to succeed


# ---------------------------------------------------------------------------
# Session tokens
# ---------------------------------------------------------------------------

def create_session_token() -> tuple[str, str]:
    """Return (raw_token, token_hash).

    raw_token  — a URL-safe base64 string (32 random bytes → 43 chars).
                 Return it to the client once; never store it.
    token_hash — sha256 hex digest of the raw token; store this in `sessions`.
    """
    raw = secrets.token_urlsafe(32)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    return raw, digest


def hash_token(raw: str) -> str:
    """Reproduce the sha256 hex digest from a raw token (for lookup on each request)."""
    return hashlib.sha256(raw.encode()).hexdigest()
