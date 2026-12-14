"""Movie routes."""
from __future__ import annotations

import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_optional_user
from app.errors import AppError, NOT_FOUND
from app.models import Movie, Rating, User, Watchlist
from app.schemas import MovieRead, MovieSummary
from app.schemas.movie import _build_poster_url
from app.schemas.recommendation import RecommendationMovie
from app.services.recommender import Recommender, get_recommender

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/movies", tags=["movies"])


def _enrich_movie(movie: Movie, user: Optional[User], db: Session) -> MovieRead:
    """Build a MovieRead with user_rating and in_watchlist when user is authenticated."""
    read = MovieRead.model_validate(movie)
    if user is not None:
        rating = db.scalar(
            select(Rating).where(Rating.user_id == user.id, Rating.movie_id == movie.id)
        )
        wl = db.scalar(
            select(Watchlist).where(Watchlist.user_id == user.id, Watchlist.movie_id == movie.id)
        )
        read.user_rating = rating.value if rating else None
        read.in_watchlist = wl is not None
    return read


@router.get("", response_model=list[MovieSummary])
def list_movies(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    genre: Optional[str] = None,
    has_poster: Optional[bool] = None,
    db: Session = Depends(get_db),
):
    stmt = select(Movie).order_by(Movie.id).offset(offset).limit(limit)
    if genre:
        stmt = stmt.where(
            func.cast(Movie.genres, __import__("sqlalchemy").Text).contains(genre)
        )
    if has_poster:
        stmt = stmt.where(Movie.poster_path.isnot(None))
    return db.scalars(stmt).all()


@router.get("/search", response_model=list[MovieSummary])
def search_movies(
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    db: Session = Depends(get_db),
):
    pattern = f"%{q}%"
    stmt = (
        select(Movie)
        .where(Movie.title.ilike(pattern))
        .order_by(Movie.year.desc().nulls_last(), Movie.title)
        .limit(limit)
    )
    return db.scalars(stmt).all()


@router.get("/{movie_id}", response_model=MovieRead)
def get_movie(
    movie_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    movie: Movie | None = db.get(Movie, movie_id)
    if movie is None:
        raise AppError(404, NOT_FOUND, f"Movie {movie_id} not found")
    return _enrich_movie(movie, current_user, db)


@router.get("/{movie_id}/similar", response_model=list[RecommendationMovie])
def get_similar_movies(
    movie_id: int,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
    db: Session = Depends(get_db),
    recommender: Recommender = Depends(get_recommender),
    current_user: Optional[User] = Depends(get_optional_user),
):
    """Return movies similar to the given film.

    Tries the ML recommender first (FAISS content similarity). Falls back to
    genre-overlap if the recommender raises, the film has no embedding, or the
    result is empty. Never returns a 500.
    """
    movie: Movie | None = db.get(Movie, movie_id)
    if movie is None:
        raise AppError(404, NOT_FOUND, f"Movie {movie_id} not found")

    try:
        ml_results = recommender.similar(db, movie_id, current_user, limit)
        if ml_results:
            return ml_results
    except Exception as exc:
        logger.warning("ML similar failed for movie %d (%s): %s", movie_id, movie.title, exc)

    return _genre_overlap_fallback(db, movie, limit)


def _genre_overlap_fallback(db: Session, movie: Movie, limit: int) -> list[RecommendationMovie]:
    def _to_rec(m: Movie) -> RecommendationMovie:
        return RecommendationMovie(
            id=m.id,
            title=m.title,
            year=m.year,
            genres=list(m.genres or []),
            poster_url=_build_poster_url(m.poster_path),
        )

    if not movie.genres:
        rows = db.scalars(
            select(Movie)
            .where(Movie.id != movie.id)
            .order_by(Movie.year.desc().nulls_last(), Movie.id.desc())
            .limit(limit)
        ).all()
        return [_to_rec(m) for m in rows]

    genre_set = set(movie.genres)
    candidates = db.scalars(select(Movie).where(Movie.id != movie.id)).all()
    scored = [
        (len(genre_set & set(m.genres or [])), m)
        for m in candidates
        if set(m.genres or []) & genre_set
    ]
    scored.sort(key=lambda x: x[0], reverse=True)
    return [_to_rec(m) for _, m in scored[:limit]]
