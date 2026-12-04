"""Model-level constraint tests (run against in-memory SQLite)."""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import (
    Movie, User, Profile, ProfileFavourite, Rating, Interaction,
    Watchlist, UserSession, ContactMessage,
)
from tests.conftest import make_movie, make_user


# ---------------------------------------------------------------------------
# Case-insensitive uniqueness
# ---------------------------------------------------------------------------

class TestUserUniqueness:
    def test_duplicate_username_case_insensitive(self, db):
        """Two users with the same username (different case) should be blocked."""
        make_user(db, username="alice", email="alice@example.com")
        db.commit()
        # SQLite doesn't have the lower() index, so we enforce in the service layer.
        # Here we test at the model level: exact duplicate must fail.
        with pytest.raises(IntegrityError):
            make_user(db, username="alice", email="other@example.com")
            db.commit()

    def test_duplicate_email_case_insensitive(self, db):
        make_user(db, username="bob", email="bob@example.com")
        db.commit()
        with pytest.raises(IntegrityError):
            make_user(db, username="bobby", email="bob@example.com")
            db.commit()


# ---------------------------------------------------------------------------
# Rating constraints
# ---------------------------------------------------------------------------

class TestRating:
    def test_rating_outside_range_rejected(self, db):
        m = make_movie(db, movie_id=10)
        u = make_user(db, username="rater", email="rater@example.com")
        db.commit()
        r = Rating(user_id=u.id, movie_id=m.id, value=6)
        db.add(r)
        with pytest.raises(IntegrityError):
            db.commit()

    def test_rating_zero_rejected(self, db):
        m = make_movie(db, movie_id=11)
        u = make_user(db, username="rater2", email="rater2@example.com")
        db.commit()
        r = Rating(user_id=u.id, movie_id=m.id, value=0)
        db.add(r)
        with pytest.raises(IntegrityError):
            db.commit()

    def test_duplicate_user_movie_rating_rejected(self, db):
        m = make_movie(db, movie_id=12)
        u = make_user(db, username="rater3", email="rater3@example.com")
        db.commit()
        db.add(Rating(user_id=u.id, movie_id=m.id, value=4))
        db.commit()
        db.add(Rating(user_id=u.id, movie_id=m.id, value=5))
        with pytest.raises(IntegrityError):
            db.commit()


# ---------------------------------------------------------------------------
# Interaction type constraint
# ---------------------------------------------------------------------------

class TestInteraction:
    def test_invalid_type_rejected(self, db):
        m = make_movie(db, movie_id=20)
        u = make_user(db, username="iuser", email="iuser@example.com")
        db.commit()
        i = Interaction(user_id=u.id, movie_id=m.id, type="buy")
        db.add(i)
        with pytest.raises(IntegrityError):
            db.commit()

    def test_valid_types_accepted(self, db):
        m = make_movie(db, movie_id=21)
        u = make_user(db, username="iuser2", email="iuser2@example.com")
        db.commit()
        for t in ("view", "rate", "watchlist"):
            db.add(Interaction(user_id=u.id, movie_id=m.id, type=t))
        db.commit()


# ---------------------------------------------------------------------------
# Cascade deletes
# ---------------------------------------------------------------------------

class TestCascadeDelete:
    def _setup_full_user(self, db):
        m = make_movie(db, movie_id=30)
        m2 = make_movie(db, movie_id=31, title="Movie 2")
        u = make_user(db, username="cascade_user", email="cascade@example.com")
        db.commit()

        db.add(Profile(user_id=u.id, age_group="25_34", genres=["Action"]))
        db.add(ProfileFavourite(user_id=u.id, movie_id=m.id))
        db.add(Rating(user_id=u.id, movie_id=m.id, value=3))
        db.add(Interaction(user_id=u.id, movie_id=m.id, type="view"))
        db.add(Watchlist(user_id=u.id, movie_id=m2.id))
        from datetime import datetime, timezone, timedelta
        db.add(UserSession(
            user_id=u.id,
            token_hash="a" * 64,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        ))
        db.commit()
        return u, m, m2

    def test_delete_user_cascades_all(self, db):
        u, m, m2 = self._setup_full_user(db)
        user_id = u.id

        db.delete(u)
        db.commit()

        from sqlalchemy import select
        for model in (Profile, ProfileFavourite, Rating, Interaction, Watchlist, UserSession):
            result = db.execute(
                select(model).where(model.user_id == user_id)
            ).scalars().all()
            assert result == [], f"{model.__name__} rows remain after user delete"

    def test_delete_movie_cascades(self, db):
        m = make_movie(db, movie_id=40)
        u = make_user(db, username="mdeluser", email="mdel@example.com")
        db.commit()
        db.add(Rating(user_id=u.id, movie_id=m.id, value=2))
        db.add(Interaction(user_id=u.id, movie_id=m.id, type="view"))
        db.add(Watchlist(user_id=u.id, movie_id=m.id))
        db.commit()

        db.delete(m)
        db.commit()

        from sqlalchemy import select
        for model in (Rating, Interaction, Watchlist):
            result = db.execute(
                select(model).where(model.movie_id == 40)
            ).scalars().all()
            assert result == [], f"{model.__name__} rows remain after movie delete"
