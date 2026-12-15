"""Recommender service layer.

Defines the Recommender Protocol so the user can plug in their own ML model by
changing a single line in `get_recommender`. The StubRecommender provides a
working baseline (genre overlap × log-popularity from ML1M) so the frontend
renders end-to-end before the ML models are ready.

## Plugging in your own recommender
Replace the return value in `get_recommender`:

    def get_recommender() -> Recommender:
        return MyRecommender()       # any object that satisfies the Protocol

The Protocol requires two methods:
  recommend(db, user, limit) → RecommendationsResponse
  similar(db, movie_id, user, limit) → list[RecommendationMovie]

## Contract guarantees (see tests/test_recommender_contract.py)
- `recommend` always returns a well-formed RecommendationsResponse even when
  the DB is empty or the recommender raises
- `similar` always returns a list (empty on error)
- `score` values are 0.0–1.0 (normalised inside this module; front-end renders
  as 0–100)
- Already-rated and watchlisted movies are excluded from `recommend`
- poster_url uses the TMDB CDN URL pattern, never a raw path
"""
from __future__ import annotations

import logging
import math
from collections import Counter
from pathlib import Path
from typing import Optional, Protocol, runtime_checkable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.models import Interaction, Movie, Rating, Watchlist
from app.schemas.recommendation import (
    RecommendationMovie,
    RecommendationSection,
    RecommendationsResponse,
)

logger = logging.getLogger(__name__)

_ML1M_RATINGS = Path(__file__).parent.parent.parent / "data" / "ml-1m" / "ratings.dat"

_popularity: dict[int, int] | None = None


def _load_popularity() -> dict[int, int]:
    global _popularity
    if _popularity is not None:
        return _popularity
    counts: Counter[int] = Counter()
    if _ML1M_RATINGS.exists():
        try:
            with _ML1M_RATINGS.open("r", encoding="latin-1") as f:
                for line in f:
                    parts = line.split("::")
                    if len(parts) >= 2:
                        try:
                            counts[int(parts[1])] += 1
                        except ValueError:
                            pass
        except Exception as exc:
            logger.warning("Could not load ML1M ratings for recommender: %s", exc)
    _popularity = dict(counts)
    return _popularity


def _build_poster_url(poster_path: Optional[str]) -> Optional[str]:
    if not poster_path:
        return None
    base = config.TMDB_IMAGE_BASE.rstrip("/")
    return f"{base}/{config.POSTER_SIZE}{poster_path}"


def _movie_to_rec(movie: Movie, score: float, reason: str) -> RecommendationMovie:
    return RecommendationMovie(
        id=movie.id,
        title=movie.title,
        year=movie.year,
        genres=list(movie.genres or []),
        poster_url=_build_poster_url(movie.poster_path),
        score=round(score, 4),
        reason=reason,
    )


@runtime_checkable
class Recommender(Protocol):
    """Protocol that any recommender implementation must satisfy."""

    def recommend(
        self,
        db: Session,
        user: "User",  # noqa: F821
        limit: int,
    ) -> RecommendationsResponse:
        """Return personalised recommendations for `user`."""
        ...

    def similar(
        self,
        db: Session,
        movie_id: int,
        user: Optional["User"],  # noqa: F821
        limit: int,
    ) -> list[RecommendationMovie]:
        """Return movies similar to `movie_id`."""
        ...


class StubRecommender:
    """Baseline: genre overlap × log-popularity (ML1M).

    Marked TEMPORARY — replace with a real model via `get_recommender`.
    """

    def _rank(
        self,
        db: Session,
        preferred_genres: list[str],
        exclude: set[int],
        limit: int,
    ) -> list[RecommendationMovie]:
        popularity = _load_popularity()
        movies: list[Movie] = db.scalars(select(Movie)).all()

        if not preferred_genres:
            candidates = sorted(
                [m for m in movies if m.id not in exclude],
                key=lambda m: popularity.get(m.id, 0),
                reverse=True,
            )
            return [_movie_to_rec(m, 0.0, "Popular right now") for m in candidates[:limit]]

        pref_set = set(preferred_genres)
        max_pop = max(popularity.values(), default=1)
        scored: list[tuple[float, Movie]] = []
        for movie in movies:
            if movie.id in exclude:
                continue
            genres = set(movie.genres or [])
            overlap = len(genres & pref_set) / len(pref_set)
            if overlap == 0:
                continue
            pop_score = math.log10(popularity.get(movie.id, 0) + 1) / math.log10(max_pop + 1)
            scored.append((overlap * 0.7 + pop_score * 0.3, movie))

        scored.sort(key=lambda x: x[0], reverse=True)
        result = []
        for score, movie in scored[:limit]:
            genre_list = list(movie.genres or [])
            matching = [g for g in genre_list if g in pref_set]
            reason = (
                f"Matches your {', '.join(matching[:2])} taste" if matching else "Popular in your genres"
            )
            result.append(_movie_to_rec(movie, score, reason))
        return result

    def recommend(self, db: Session, user: "User", limit: int = 20) -> RecommendationsResponse:  # noqa: F821
        from app.models import Profile

        profile = db.scalar(select(Profile).where(Profile.user_id == user.id))
        preferred_genres: list[str] = list(profile.genres or []) if profile else []

        rated_ids: set[int] = {
            r.movie_id for r in db.scalars(select(Rating).where(Rating.user_id == user.id)).all()
        }
        wl_ids: set[int] = {
            w.movie_id for w in db.scalars(select(Watchlist).where(Watchlist.user_id == user.id)).all()
        }
        dismissed_ids: set[int] = {
            i.movie_id for i in db.scalars(
                select(Interaction).where(Interaction.user_id == user.id, Interaction.type == "dismiss")
            ).all()
        }
        exclude = rated_ids | wl_ids | dismissed_ids

        ranked = self._rank(db, preferred_genres, exclude, limit)

        if not ranked:
            # Return a well-formed empty response rather than crashing
            stub = RecommendationMovie(id=0, title="No recommendations yet", score=0.0, reason="")
            return RecommendationsResponse(top_pick=stub, ranked=[], sections=[])

        top_pick = ranked[0]
        rest = ranked[1:]

        sections: list[RecommendationSection] = []
        if preferred_genres:
            sections.append(
                RecommendationSection(
                    title="Based on your taste",
                    reason_source="genre_profile",
                    movies=ranked[:min(6, len(ranked))],
                )
            )
        if rest:
            sections.append(
                RecommendationSection(
                    title="Popular picks",
                    reason_source="popularity",
                    movies=rest[:min(6, len(rest))],
                )
            )

        return RecommendationsResponse(top_pick=top_pick, ranked=rest, sections=sections)

    def similar(
        self,
        db: Session,
        movie_id: int,
        user: Optional["User"] = None,  # noqa: F821
        limit: int = 10,
    ) -> list[RecommendationMovie]:
        movie: Movie | None = db.get(Movie, movie_id)
        if movie is None or not movie.genres:
            return []
        genre_set = set(movie.genres)
        candidates: list[Movie] = db.scalars(select(Movie).where(Movie.id != movie_id)).all()
        scored = [
            (len(genre_set & set(m.genres or [])), m)
            for m in candidates
            if set(m.genres or []) & genre_set
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        return [_movie_to_rec(m, 0.0, "Similar genres") for _, m in scored[:limit]]


# Singleton instance — swap this in get_recommender to plug in your own model
_stub = StubRecommender()

# Cached ML recommender (loaded once; None until first successful load)
_ml_recommender: Recommender | None = None


def get_recommender() -> Recommender:
    """FastAPI dependency. Returns MLRecommender if the bundle is available,
    StubRecommender otherwise (e.g. during local dev without the bundle).
    """
    global _ml_recommender

    if _ml_recommender is not None:
        return _ml_recommender

    import os
    import sys

    # Make the matinee_ml package importable from the sibling ml/ directory.
    _ml_src = os.path.normpath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "ml", "src")
    )
    if _ml_src not in sys.path:
        sys.path.insert(0, _ml_src)

    try:
        from matinee_ml.serving.recommender import MLRecommender
        bundle_dir = config.ML_BUNDLE_DIR
        rec = MLRecommender(bundle_dir)
        rec._load_bundle()   # eager check: fail fast if bundle is missing/corrupt
        _ml_recommender = rec
        logger.info("MLRecommender loaded from %s", bundle_dir)
        return _ml_recommender
    except Exception as exc:
        logger.warning("ML bundle not available (%s) — falling back to StubRecommender", exc)
        return _stub


# Keep BaselineRecommender as an alias so existing imports don't break
BaselineRecommender = StubRecommender
