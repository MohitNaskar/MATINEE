"""Tests for GET /movies/{id}/similar — ML path, fallback, and response shape."""
from __future__ import annotations

import itertools

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.models import Movie
from app.schemas.recommendation import RecommendationMovie
from app.services.recommender import get_recommender

_ip = itertools.count(220)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _movie(db, mid: int, title: str, genres=None) -> Movie:
    m = Movie(id=mid, title=title, year=2001, genres=genres or ["Action"])
    db.add(m)
    db.flush()
    return m


def _rm(mid: int, title: str = "T", score: float = 0.9, reason: str = "ML") -> RecommendationMovie:
    return RecommendationMovie(id=mid, title=title, year=2001, genres=["Action"],
                               score=score, reason=reason)


# ---------------------------------------------------------------------------
# Stub recommenders
# ---------------------------------------------------------------------------

class _FixedRec:
    """Returns a fixed list from similar()."""
    def __init__(self, results: list[RecommendationMovie]):
        self._results = results

    def similar(self, db, movie_id: int, user=None, limit: int = 10):
        return self._results

    def recommend(self, db, user, limit: int = 20):  # pragma: no cover
        raise NotImplementedError


class _RaisingRec:
    """similar() always raises."""
    def similar(self, db, movie_id: int, user=None, limit: int = 10):
        raise RuntimeError("bundle unavailable")

    def recommend(self, db, user, limit: int = 20):  # pragma: no cover
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def client_rec(db):
    """Factory — call with a Recommender to get a TestClient."""
    ip = f"10.1.{next(_ip) % 253 + 1}.1"

    def make(rec):
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_recommender] = lambda: rec
        return TestClient(app, raise_server_exceptions=True,
                          headers={"X-Forwarded-For": ip})

    yield make
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_ml_path_excludes_source_film(client_rec, db):
    _movie(db, 3001, "Source Film", ["Action"])
    _movie(db, 3002, "Similar A", ["Action"])
    _movie(db, 3003, "Similar B", ["Sci-Fi"])

    c = client_rec(_FixedRec([_rm(3002, "Similar A"), _rm(3003, "Similar B")]))
    r = c.get("/movies/3001/similar?limit=5")

    assert r.status_code == 200
    ids = [m["id"] for m in r.json()]
    assert 3001 not in ids, "source film must not appear in results"
    assert 3002 in ids
    assert 3003 in ids


def test_ml_path_response_shape_matches_frontend_movie_type(client_rec, db):
    """Response fields must satisfy the frontend Movie interface."""
    _movie(db, 3010, "Source", ["Drama"])
    _movie(db, 3011, "Result Film", ["Drama"])

    c = client_rec(_FixedRec([_rm(3011, "Result Film", score=0.85, reason="Shared mood")]))
    r = c.get("/movies/3010/similar?limit=5")

    assert r.status_code == 200
    item = r.json()[0]
    # Required fields
    assert "id" in item
    assert "title" in item
    assert "year" in item
    assert isinstance(item["genres"], list)
    # Richer fields present and correct
    assert item["score"] == pytest.approx(0.85)
    assert item["reason"] == "Shared mood"


def test_fallback_when_recommender_raises(client_rec, db):
    """ML exception → genre-overlap fallback, never a 500."""
    _movie(db, 3020, "Source Film", ["Comedy"])
    _movie(db, 3021, "Comedy A", ["Comedy"])
    _movie(db, 3022, "Drama B", ["Drama"])

    c = client_rec(_RaisingRec())
    r = c.get("/movies/3020/similar?limit=5")

    assert r.status_code == 200
    ids = [m["id"] for m in r.json()]
    assert 3020 not in ids
    assert 3021 in ids      # genre overlap match
    assert 3022 not in ids  # no genre overlap


def test_fallback_when_ml_returns_empty(client_rec, db):
    """ML returns [] → genre-overlap fallback must be used."""
    _movie(db, 3030, "Source", ["Animation"])
    _movie(db, 3031, "Also Animation", ["Animation"])

    c = client_rec(_FixedRec([]))
    r = c.get("/movies/3030/similar?limit=5")

    assert r.status_code == 200
    ids = [m["id"] for m in r.json()]
    assert 3030 not in ids
    assert 3031 in ids


def test_film_not_in_bundle_falls_back(client_rec, db):
    """Film absent from ML bundle: ML returns [], fallback kicks in."""
    _movie(db, 3040, "Unknown Film", ["Thriller"])
    _movie(db, 3041, "Thriller Match", ["Thriller"])

    c = client_rec(_FixedRec([]))  # simulate: movie not indexed
    r = c.get("/movies/3040/similar?limit=5")

    assert r.status_code == 200
    ids = [m["id"] for m in r.json()]
    assert 3040 not in ids
    assert 3041 in ids


def test_nonexistent_movie_404(client_rec, db):
    c = client_rec(_FixedRec([]))
    r = c.get("/movies/99990/similar")
    assert r.status_code == 404


def test_unsigned_request_is_allowed(client_rec, db):
    """Endpoint must work for signed-out users."""
    _movie(db, 3050, "Public Film", ["Action"])
    _movie(db, 3051, "Also Action", ["Action"])

    c = client_rec(_FixedRec([_rm(3051, "Also Action")]))
    # No login, no CSRF header
    r = c.get("/movies/3050/similar")
    assert r.status_code == 200
    assert any(m["id"] == 3051 for m in r.json())


def test_ml_results_take_priority_over_genre_overlap(client_rec, db):
    """When ML returns results, they must be used (not the fallback list)."""
    _movie(db, 3060, "Source", ["Action"])
    _movie(db, 3061, "Genre Sibling", ["Action"])  # would appear in fallback
    _movie(db, 3062, "ML Pick", ["Romance"])        # different genre — only ML would return this

    c = client_rec(_FixedRec([_rm(3062, "ML Pick")]))
    r = c.get("/movies/3060/similar?limit=5")

    assert r.status_code == 200
    ids = [m["id"] for m in r.json()]
    assert 3062 in ids   # ML result present
    assert 3061 not in ids  # fallback result absent when ML succeeds
