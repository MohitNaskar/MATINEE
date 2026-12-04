"""Recommender Protocol contract tests.

These run against the StubRecommender now and against any custom recommender
later — just pass an instance to `run_contract`.

Usage:
    python -m pytest tests/test_recommender_contract.py -v
"""
from __future__ import annotations

import os
os.environ.setdefault("ENV", "dev")

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.db.base import Base
from app.models import Movie, User, Profile
from app.schemas.recommendation import RecommendationsResponse, RecommendationMovie
from app.services.recommender import StubRecommender, Recommender
import uuid


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def _engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="module")
def _db(_engine):
    Session_ = sessionmaker(bind=_engine, autocommit=False, autoflush=False)
    db = Session_()
    # Seed a small catalogue
    movies = [
        Movie(id=1, title="Action A", year=2000, genres=["Action"]),
        Movie(id=2, title="Sci-Fi B", year=2001, genres=["Sci-Fi"]),
        Movie(id=3, title="Action Sci-Fi C", year=2002, genres=["Action", "Sci-Fi"]),
        Movie(id=4, title="Drama D", year=2003, genres=["Drama"]),
        Movie(id=5, title="Action Drama E", year=2004, genres=["Action", "Drama"]),
    ]
    for m in movies:
        db.merge(m)
    db.commit()
    yield db
    db.close()


@pytest.fixture(scope="module")
def _user(_db):
    u = User(
        display_name="Test User",
        username="testuser",
        email="test@example.com",
        password_hash="x",
    )
    _db.add(u)
    _db.commit()
    _db.refresh(u)
    return u


@pytest.fixture(scope="module")
def _profile(_db, _user):
    p = Profile(user_id=_user.id, age_group="25_34", genres=["Action", "Sci-Fi"])
    _db.add(p)
    _db.commit()
    return p


# ---------------------------------------------------------------------------
# Contract
# ---------------------------------------------------------------------------

def run_contract(recommender: Recommender, db: Session, user: User) -> None:
    """Assert the Protocol contract for any Recommender implementation."""
    result = recommender.recommend(db, user, limit=10)

    # Shape
    assert isinstance(result, RecommendationsResponse)
    assert isinstance(result.top_pick, RecommendationMovie)
    assert isinstance(result.ranked, list)
    assert isinstance(result.sections, list)

    # Scores 0–1
    all_movies = [result.top_pick] + result.ranked
    for section in result.sections:
        all_movies += section.movies
    for m in all_movies:
        if m.score is not None:
            assert 0.0 <= m.score <= 1.0, f"score {m.score} out of range for movie {m.id}"

    # poster_url is never a bare path starting with /
    for m in all_movies:
        if m.poster_url is not None:
            assert m.poster_url.startswith("http"), f"poster_url is not a URL: {m.poster_url}"


def test_stub_recommender_contract(_db, _user, _profile):
    recommender = StubRecommender()
    run_contract(recommender, _db, _user)


def test_similar_contract(_db):
    recommender = StubRecommender()
    result = recommender.similar(_db, movie_id=3, user=None, limit=5)
    assert isinstance(result, list)
    for item in result:
        assert isinstance(item, RecommendationMovie)
        assert item.id != 3  # must not include the queried movie


def test_similar_nonexistent_movie(_db):
    recommender = StubRecommender()
    result = recommender.similar(_db, movie_id=99999, user=None, limit=5)
    assert result == []


def test_recommend_no_profile(_db, _user):
    """Should degrade gracefully with no profile."""
    recommender = StubRecommender()
    # User with no profile — give it a unique email/username
    no_profile_user = User(
        display_name="No Profile",
        username="noprofile2",
        email="noprofile2@example.com",
        password_hash="x",
    )
    _db.add(no_profile_user)
    _db.commit()
    result = recommender.recommend(_db, no_profile_user, limit=5)
    assert isinstance(result, RecommendationsResponse)


def test_recommend_empty_db():
    """Should return a well-formed response (not crash) when DB is empty."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    user = User(
        display_name="X", username="xu", email="x@x.com", password_hash="x"
    )
    db.add(user)
    db.commit()
    recommender = StubRecommender()
    result = recommender.recommend(db, user, limit=5)
    assert isinstance(result, RecommendationsResponse)
    db.close()
