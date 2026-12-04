"""Watchlist routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_current_user
from app.errors import AppError, CONFLICT, NOT_FOUND
from app.models import Interaction, Movie, User, Watchlist
from app.schemas import MovieSummary

router = APIRouter(prefix="/users/me/watchlist", tags=["watchlist"])


@router.get("", response_model=list[MovieSummary])
def list_watchlist(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    entries = db.scalars(
        select(Watchlist)
        .where(Watchlist.user_id == current_user.id)
        .order_by(Watchlist.added_at.desc())
    ).all()
    movies = []
    for entry in entries:
        movie: Movie | None = db.get(Movie, entry.movie_id)
        if movie:
            movies.append(movie)
    return movies


@router.post("/{movie_id}", status_code=201)
def add_to_watchlist(
    movie_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    movie: Movie | None = db.get(Movie, movie_id)
    if movie is None:
        raise AppError(404, NOT_FOUND, f"Movie {movie_id} not found")

    existing = db.scalar(
        select(Watchlist).where(
            Watchlist.user_id == current_user.id, Watchlist.movie_id == movie_id
        )
    )
    if existing:
        raise AppError(409, CONFLICT, "Movie already in watchlist")

    db.add(Watchlist(user_id=current_user.id, movie_id=movie_id))
    db.add(Interaction(user_id=current_user.id, movie_id=movie_id, type="watchlist"))
    db.commit()
    return {"movie_id": movie_id}


@router.delete("/{movie_id}", status_code=204)
def remove_from_watchlist(
    movie_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    entry: Watchlist | None = db.scalar(
        select(Watchlist).where(
            Watchlist.user_id == current_user.id, Watchlist.movie_id == movie_id
        )
    )
    if entry is None:
        raise AppError(404, NOT_FOUND, "Movie not in watchlist")
    db.delete(entry)
    db.commit()
