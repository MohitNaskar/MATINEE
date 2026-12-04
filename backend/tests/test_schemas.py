"""Pydantic schema tests."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.user import UserCreate, UserRead
from app.schemas.profile import ProfileUpdate
import uuid
from datetime import datetime, timezone


# ---------------------------------------------------------------------------
# UserCreate
# ---------------------------------------------------------------------------

class TestUserCreate:
    def _valid(self, **overrides):
        defaults = dict(
            display_name="Alice",
            username="alice_01",
            email="alice@example.com",
            password="Passw0rd!",
        )
        defaults.update(overrides)
        return UserCreate(**defaults)

    def test_valid_user_accepted(self):
        u = self._valid()
        assert u.username == "alice_01"

    def test_invalid_username_rejected(self):
        with pytest.raises(ValidationError):
            self._valid(username="ALICE")  # uppercase not allowed

    def test_weak_password_rejected(self):
        with pytest.raises(ValidationError):
            self._valid(password="password")  # no digit or symbol


# ---------------------------------------------------------------------------
# UserRead — no password_hash
# ---------------------------------------------------------------------------

class TestUserRead:
    def test_no_password_hash_field(self):
        assert "password_hash" not in UserRead.model_fields


# ---------------------------------------------------------------------------
# ProfileUpdate
# ---------------------------------------------------------------------------

class TestProfileUpdate:
    def test_unknown_genre_rejected(self):
        with pytest.raises(ValidationError):
            ProfileUpdate(age_group="25_34", genres=["InvalidGenre"])

    def test_too_many_favourites_rejected(self):
        with pytest.raises(ValidationError):
            ProfileUpdate(age_group="25_34", favourite_movie_ids=[1, 2, 3, 4, 5, 6])

    def test_exactly_5_favourites_accepted(self):
        p = ProfileUpdate(age_group="25_34", favourite_movie_ids=[1, 2, 3, 4, 5])
        assert len(p.favourite_movie_ids) == 5

    def test_invalid_age_group_rejected(self):
        with pytest.raises(ValidationError):
            ProfileUpdate(age_group="unknown_group")

    def test_valid_genres_accepted(self):
        p = ProfileUpdate(age_group="18_24", genres=["Action", "Drama"])
        assert "Action" in p.genres
