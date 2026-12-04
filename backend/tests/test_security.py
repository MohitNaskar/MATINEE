"""Security module tests."""
from __future__ import annotations

import pytest

from app.security import (
    hash_password, verify_password, needs_rehash, verify_dummy,
    create_session_token, hash_token,
)
from app.constants import validate_password


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------

class TestPasswordHashing:
    VALID = "Passw0rd!"

    def test_hash_does_not_contain_plain_text(self):
        h = hash_password(self.VALID)
        assert self.VALID not in h

    def test_verify_correct_password(self):
        h = hash_password(self.VALID)
        assert verify_password(self.VALID, h) is True

    def test_verify_wrong_password(self):
        h = hash_password(self.VALID)
        assert verify_password("WrongPass1!", h) is False

    def test_needs_rehash_false_for_fresh_hash(self):
        h = hash_password(self.VALID)
        assert needs_rehash(h) is False

    def test_too_long_password_rejected(self):
        with pytest.raises(ValueError):
            hash_password("A1!" + "x" * 126)  # 129 chars

    def test_verify_dummy_runs_without_error(self):
        verify_dummy()  # must not raise


# ---------------------------------------------------------------------------
# Password policy
# ---------------------------------------------------------------------------

class TestPasswordPolicy:
    def test_valid_password_accepted(self):
        assert validate_password("Passw0rd!") == []

    def test_too_short_rejected(self):
        errors = validate_password("Ab1!")
        assert any("8 characters" in e for e in errors), errors

    def test_no_uppercase_rejected(self):
        errors = validate_password("passw0rd!")
        assert any("capital" in e for e in errors), errors

    def test_no_digit_rejected(self):
        errors = validate_password("Password!")
        assert any("digit" in e for e in errors), errors

    def test_no_symbol_rejected(self):
        errors = validate_password("Password1")
        assert any("symbol" in e for e in errors), errors

    def test_too_long_rejected(self):
        errors = validate_password("A1!" + "x" * 126)
        assert any("128" in e for e in errors), errors


# ---------------------------------------------------------------------------
# Session tokens
# ---------------------------------------------------------------------------

class TestSessionToken:
    def test_raw_token_not_stored(self):
        raw, digest = create_session_token()
        assert raw not in digest

    def test_digest_is_sha256_hex(self):
        _, digest = create_session_token()
        assert len(digest) == 64
        assert all(c in "0123456789abcdef" for c in digest)

    def test_hash_token_matches_stored_digest(self):
        raw, digest = create_session_token()
        assert hash_token(raw) == digest

    def test_tokens_are_unique(self):
        tokens = {create_session_token()[0] for _ in range(50)}
        assert len(tokens) == 50
