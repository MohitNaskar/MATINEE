"""Phase 10: MLRecommender integration tests.

TestMLRecommenderInit    — bundle lazy-loading
TestMLRecommenderRecommend — recommend() with mock DB
TestMLRecommenderSimilar   — similar() with mock DB
TestMLRecommenderFallback  — fallback paths (empty seeds, unknown movie)
TestFormatNormalization    — age_group / gender translation
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path
from typing import Optional
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

ML_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ML_ROOT.parent / "backend"
sys.path.insert(0, str(ML_ROOT / "src"))
# Add backend so `app` package is importable (models are schema-only, no DB connection at import)
if BACKEND_DIR.exists():
    sys.path.insert(0, str(BACKEND_DIR))

BUNDLE_DIR = ML_ROOT / "artifacts" / "v1"
ARTIFACTS_AVAILABLE = BUNDLE_DIR.exists() and (BUNDLE_DIR / "config.json").exists()

from matinee_ml.serving.recommender import _AGE_GROUP_MAP, _AGE_BUCKET_ORDER, MLRecommender


# ---------------------------------------------------------------------------
# Minimal stub objects that look like SQLAlchemy / backend models
# ---------------------------------------------------------------------------

class _FakeRating:
    def __init__(self, movie_id: int, value: float):
        self.movie_id = movie_id
        self.value = value


class _FakeWatchlist:
    def __init__(self, movie_id: int):
        self.movie_id = movie_id


class _FakeProfile:
    def __init__(self, age_group: str = "25_34", gender: str = "male"):
        self.age_group = age_group
        self.gender = gender


class _FakeFavourite:
    def __init__(self, movie_id: int):
        self.movie_id = movie_id


class _FakeMovie:
    def __init__(self, movie_id: int, title: str = "Test Movie",
                 year: int = 1990, genres: list | None = None,
                 poster_path: str | None = None):
        self.id = movie_id
        self.title = title
        self.year = year
        self.genres = genres or ["Action"]
        self.poster_path = poster_path


class _FakeDB:
    """Minimal DB session mock with configurable return values."""

    def __init__(
        self,
        ratings: list[_FakeRating] | None = None,
        watchlist: list[_FakeWatchlist] | None = None,
        profile: _FakeProfile | None = None,
        favourites: list[_FakeFavourite] | None = None,
        movies: list[_FakeMovie] | None = None,
    ):
        self._ratings = ratings or []
        self._watchlist = watchlist or []
        self._profile = profile or _FakeProfile()
        self._favourites = favourites or []
        self._movies: dict[int, _FakeMovie] = {m.id: m for m in (movies or [])}

    def scalars(self, stmt):
        """Very simplified: use the WHERE clause object to decide which list to return."""
        entity = getattr(stmt, '_entity', None)
        # We identify the model by its __tablename__ attribute
        # accessed via the select entity.
        # Easier: inspect the string representation
        s = str(stmt)
        if 'ratings' in s.lower():
            return _List(self._ratings)
        if 'watchlist' in s.lower():
            return _List(self._watchlist)
        if 'profile_favourites' in s.lower():
            return _List(self._favourites)
        # For Movie bulk lookup — return matching movies
        if 'movies' in s.lower():
            return _List(list(self._movies.values()))
        return _List([])

    def scalar(self, stmt):
        s = str(stmt)
        if 'profiles' in s.lower():
            return self._profile
        return None

    def get(self, model, key):
        if hasattr(model, '__tablename__') and model.__tablename__ == 'movies':
            return self._movies.get(key)
        return None


class _List:
    def __init__(self, items):
        self._items = items

    def all(self):
        return self._items


class _FakeUser:
    def __init__(self):
        self.id = uuid.uuid4()


# ---------------------------------------------------------------------------
# TestFormatNormalization (no bundle needed)
# ---------------------------------------------------------------------------

class TestFormatNormalization:
    def test_age_group_map_coverage(self):
        expected_backend = ["under_18", "18_24", "25_34", "35_44", "45_49", "50_plus"]
        for ag in expected_backend:
            assert ag in _AGE_GROUP_MAP, f"Missing: {ag}"

    def test_age_group_map_values_in_ml_format(self):
        # All ML values should use hyphens (except under_18)
        for backend_key, ml_val in _AGE_GROUP_MAP.items():
            if backend_key != "under_18":
                assert "-" in ml_val or ml_val == "under_18", (
                    f"{backend_key} → {ml_val} should use hyphens"
                )

    def test_age_bucket_order_has_all_ml_values(self):
        for ml_val in _AGE_GROUP_MAP.values():
            assert ml_val in _AGE_BUCKET_ORDER, f"ML age group {ml_val} missing from bucket order"

    def test_all_ml_age_groups_have_ordinal(self):
        for key, ordinal in _AGE_BUCKET_ORDER.items():
            assert isinstance(ordinal, int)
            assert 0 <= ordinal <= 6


# ---------------------------------------------------------------------------
# TestMLRecommenderInit
# ---------------------------------------------------------------------------

class TestMLRecommenderInit:
    def test_instantiation(self):
        rec = MLRecommender("/tmp/nonexistent_bundle")
        assert rec._bundle is None   # lazy — not loaded yet

    def test_bundle_path_stored(self):
        rec = MLRecommender("/some/path")
        assert rec._bundle_dir == Path("/some/path")

    def test_ytye_initially_none(self):
        rec = MLRecommender("/some/path")
        assert rec._YTY is None


# ---------------------------------------------------------------------------
# Shared fixtures for tests that need the real bundle
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def rec():
    """Real MLRecommender backed by the actual bundle."""
    return MLRecommender(BUNDLE_DIR)


@pytest.fixture(scope="module")
def bundle(rec):
    return rec._load_bundle()


@pytest.fixture(scope="module")
def first_movie_id(bundle):
    """A valid ML1M movie ID present in both mapping and movies_meta."""
    mid = bundle.mapping.idx2movie_id[0]
    return int(mid)


@pytest.fixture(scope="module")
def first_five_movie_ids(bundle):
    return [int(bundle.mapping.idx2movie_id[i]) for i in range(5)]


# ---------------------------------------------------------------------------
# TestMLRecommenderRecommend
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not ARTIFACTS_AVAILABLE, reason="artifacts/v1 not yet exported")
class TestMLRecommenderRecommend:

    def _make_db(self, bundle, n_ratings: int = 5, fav_count: int = 0,
                 include_watchlist: bool = False) -> _FakeDB:
        """Build a fake DB with n_ratings on the first n movies in the bundle."""
        movie_ids = [int(bundle.mapping.idx2movie_id[i]) for i in range(n_ratings + fav_count + 3)]

        ratings = [_FakeRating(mid, float((i % 5) + 1)) for i, mid in enumerate(movie_ids[:n_ratings])]
        favs = [_FakeFavourite(mid) for mid in movie_ids[n_ratings:n_ratings + fav_count]]
        wl = [_FakeWatchlist(movie_ids[0])] if include_watchlist else []

        # Build enough fake Movie objects so the DB mock can return them
        movies = [_FakeMovie(mid, f"Movie {mid}", 1990 + (i % 30), ["Action", "Drama"])
                  for i, mid in enumerate(movie_ids)]
        # Also add extra movies (candidates that aren't seeds)
        extra_ids = [int(bundle.mapping.idx2movie_id[i]) for i in range(n_ratings + fav_count + 3, 60)]
        movies += [_FakeMovie(mid, f"Movie {mid}", 1990, ["Comedy"]) for mid in extra_ids]

        return _FakeDB(
            ratings=ratings, watchlist=wl, profile=_FakeProfile(),
            favourites=favs, movies=movies,
        )

    def test_recommend_returns_response(self, rec, bundle):
        db = self._make_db(bundle, n_ratings=5)
        resp = rec.recommend(db, _FakeUser(), limit=10)
        from matinee_ml.serving.recommender import MLRecommender as _
        # Validate response has expected structure
        assert hasattr(resp, 'top_pick')
        assert hasattr(resp, 'ranked')
        assert hasattr(resp, 'sections')

    def test_recommend_top_pick_score_in_range(self, rec, bundle):
        db = self._make_db(bundle, n_ratings=5)
        resp = rec.recommend(db, _FakeUser(), limit=10)
        assert resp.top_pick.score is not None
        assert 0.0 <= resp.top_pick.score <= 1.0

    def test_recommend_all_scores_in_range(self, rec, bundle):
        db = self._make_db(bundle, n_ratings=5)
        resp = rec.recommend(db, _FakeUser(), limit=10)
        all_recs = [resp.top_pick] + list(resp.ranked)
        for r in all_recs:
            assert 0.0 <= (r.score or 0.0) <= 1.0, f"score={r.score} out of range"

    def test_recommend_has_reasons(self, rec, bundle):
        db = self._make_db(bundle, n_ratings=5)
        resp = rec.recommend(db, _FakeUser(), limit=5)
        all_recs = [resp.top_pick] + list(resp.ranked)
        for r in all_recs:
            assert r.reason and len(r.reason) > 0

    def test_recommend_no_seeds_uses_fallback(self, rec, bundle):
        """Zero seeds → demographic / popularity fallback, still returns valid response."""
        db = self._make_db(bundle, n_ratings=0)
        resp = rec.recommend(db, _FakeUser(), limit=5)
        assert hasattr(resp, 'top_pick')

    def test_recommend_with_favourites(self, rec, bundle):
        db = self._make_db(bundle, n_ratings=3, fav_count=2)
        resp = rec.recommend(db, _FakeUser(), limit=5)
        assert hasattr(resp, 'top_pick')

    def test_recommend_watchlist_exclusion(self, rec, bundle):
        """Watchlisted movie should not appear in recommendations."""
        db = self._make_db(bundle, n_ratings=5, include_watchlist=True)
        wl_mid = int(bundle.mapping.idx2movie_id[0])  # first movie is watchlisted
        resp = rec.recommend(db, _FakeUser(), limit=20)
        all_ids = {r.id for r in [resp.top_pick] + list(resp.ranked)}
        assert wl_mid not in all_ids, "Watchlisted movie appeared in recommendations"

    def test_recommend_error_returns_valid_fallback(self, bundle):
        """If the bundle raises, recommend() returns a valid response not an exception."""
        rec = MLRecommender("/nonexistent/bundle/path", verify_checksums=False)
        db = _FakeDB()
        resp = rec.recommend(db, _FakeUser(), limit=5)
        assert hasattr(resp, 'top_pick')


# ---------------------------------------------------------------------------
# TestMLRecommenderSimilar
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not ARTIFACTS_AVAILABLE, reason="artifacts/v1 not yet exported")
class TestMLRecommenderSimilar:

    def _make_db_for_similar(self, bundle, exclude_movie_id: int) -> _FakeDB:
        # Provide fake Movie objects for all candidates
        movie_ids = [int(bundle.mapping.idx2movie_id[i]) for i in range(50)]
        movies = [_FakeMovie(mid, f"Movie {mid}", 1990 + (i % 30), ["Action", "Drama"])
                  for i, mid in enumerate(movie_ids)]
        return _FakeDB(movies=movies)

    def test_similar_returns_list(self, rec, bundle, first_movie_id):
        db = self._make_db_for_similar(bundle, first_movie_id)
        result = rec.similar(db, first_movie_id, limit=5)
        assert isinstance(result, list)

    def test_similar_scores_in_range(self, rec, bundle, first_movie_id):
        db = self._make_db_for_similar(bundle, first_movie_id)
        result = rec.similar(db, first_movie_id, limit=5)
        for r in result:
            assert 0.0 <= (r.score or 0.0) <= 1.0

    def test_similar_excludes_query_movie(self, rec, bundle, first_movie_id):
        db = self._make_db_for_similar(bundle, first_movie_id)
        result = rec.similar(db, first_movie_id, limit=10)
        result_ids = {r.id for r in result}
        assert first_movie_id not in result_ids, "Query movie appeared in similar results"

    def test_similar_unknown_movie_returns_empty(self, rec, bundle):
        db = _FakeDB()
        result = rec.similar(db, movie_id=99999999, limit=5)
        assert result == []

    def test_similar_error_returns_empty(self, bundle):
        rec = MLRecommender("/nonexistent/bundle", verify_checksums=False)
        db = _FakeDB()
        result = rec.similar(db, movie_id=1, limit=5)
        assert isinstance(result, list)
        assert len(result) == 0


# ---------------------------------------------------------------------------
# TestMLRecommenderFallback
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not ARTIFACTS_AVAILABLE, reason="artifacts/v1 not yet exported")
class TestMLRecommenderFallback:

    def test_fallback_response_valid(self, rec, bundle):
        """_popularity_fallback returns a well-formed RecommendationsResponse."""
        movie_ids = [int(bundle.mapping.idx2movie_id[i]) for i in range(20)]
        movies = [_FakeMovie(mid, f"Movie {mid}") for mid in movie_ids]
        db = _FakeDB(movies=movies)
        resp = rec._popularity_fallback(db, set(), limit=5)
        assert hasattr(resp, 'top_pick')
        assert hasattr(resp, 'sections')

    def test_fallback_scores_descending(self, rec, bundle):
        """Popularity fallback scores should be non-increasing."""
        movie_ids = [int(bundle.mapping.idx2movie_id[i]) for i in range(10)]
        movies = [_FakeMovie(mid, f"Movie {mid}") for mid in movie_ids]
        db = _FakeDB(movies=movies)
        resp = rec._popularity_fallback(db, set(), limit=5)
        recs = [resp.top_pick] + list(resp.ranked)
        scores = [r.score for r in recs if r.score is not None]
        for i in range(len(scores) - 1):
            assert scores[i] >= scores[i + 1], "Popularity fallback not in descending order"

    def test_fallback_excludes_seen_movies(self, rec, bundle):
        movie_ids = [int(bundle.mapping.idx2movie_id[i]) for i in range(10)]
        exclude = {movie_ids[0]}
        movies = [_FakeMovie(mid, f"Movie {mid}") for mid in movie_ids]
        db = _FakeDB(movies=movies)
        resp = rec._popularity_fallback(db, exclude, limit=5)
        recs = [resp.top_pick] + list(resp.ranked)
        result_ids = {r.id for r in recs if r.id != 0}
        assert movie_ids[0] not in result_ids


# ---------------------------------------------------------------------------
# TestBundleIntegration
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not ARTIFACTS_AVAILABLE, reason="artifacts/v1 not yet exported")
class TestBundleIntegration:

    def test_bundle_loads_successfully(self, rec):
        b = rec._load_bundle()
        assert b is not None

    def test_ytye_computed_on_load(self, rec):
        rec._load_bundle()
        assert rec._YTY is not None
        assert rec._YTY.shape == (rec._bundle.als_item_factors.shape[1],) * 2

    def test_bundle_has_item_features(self, bundle):
        assert hasattr(bundle, 'item_features')
        assert bundle.item_features.shape == (bundle.n_items, 3)

    def test_bundle_has_movies_meta(self, bundle):
        assert hasattr(bundle, 'movies_meta')
        assert len(bundle.movies_meta) == bundle.n_items

    def test_movies_meta_has_title_genres(self, bundle, first_movie_id):
        meta = bundle.movies_meta.get(str(first_movie_id))
        assert meta is not None
        assert "title" in meta
        assert "genres" in meta
        assert isinstance(meta["genres"], list)

    def test_ytye_is_symmetric(self, rec):
        rec._load_bundle()
        YTY = rec._YTY
        assert YTY is not None
        diff = np.abs(YTY - YTY.T).max()
        assert diff < 1e-5, f"Y^T Y is not symmetric: max_diff={diff}"
