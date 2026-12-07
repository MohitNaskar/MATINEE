"""Movie routes."""
from __future__ import annotations

from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_optional_user
from app.errors import AppError, NOT_FOUND
from app.models import Movie, Rating, User, Watchlist
from app.schemas import MovieRead, MovieSummary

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


@router.get("/{movie_id}/similar", response_model=list[MovieSummary])
def get_similar_movies(
    movie_id: int,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
    db: Session = Depends(get_db),
):
    """Return movies that share the most genres with the given movie.

    Falls back to recently added movies if the movie has no genres.
    Returns up to `limit` results, excluding the requested movie itself.
    """
    movie: Movie | None = db.get(Movie, movie_id)
    if movie is None:
        raise AppError(404, NOT_FOUND, f"Movie {movie_id} not found")

    if not movie.genres:
        # No genres: return most recent non-identical movies
        stmt = (
            select(Movie)
            .where(Movie.id != movie_id)
            .order_by(Movie.year.desc().nulls_last(), Movie.id.desc())
            .limit(limit)
        )
        return db.scalars(stmt).all()

    # Rank other movies by genre overlap count
    genre_set = set(movie.genres)
    candidates: list[Movie] = db.scalars(
        select(Movie).where(Movie.id != movie_id)
    ).all()

    scored = [
        (len(genre_set & set(m.genres or [])), m)
        for m in candidates
        if set(m.genres or []) & genre_set
    ]
    scored.sort(key=lambda x: x[0], reverse=True)
    return [m for _, m in scored[:limit]]
