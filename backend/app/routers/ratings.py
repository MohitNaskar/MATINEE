"""Ratings routes: list, upsert, delete."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_current_user
from app.errors import AppError, NOT_FOUND
from app.models import Interaction, Movie, Rating, User
from app.schemas import RatingRead
from app.schemas.rating_extended import RatingWithMovie

router = APIRouter(tags=["ratings"])


class RatingValueBody(BaseModel):
    value: Annotated[int, Field(ge=1, le=5)]


@router.get("/users/me/ratings", response_model=list[RatingWithMovie])
def list_ratings(
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ratings = db.scalars(
        select(Rating)
        .where(Rating.user_id == current_user.id)
        .order_by(Rating.updated_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    result = []
    for r in ratings:
        movie: Movie | None = db.get(Movie, r.movie_id)
        result.append(
            RatingWithMovie(
                id=r.id,
                user_id=r.user_id,
                movie_id=r.movie_id,
                value=r.value,
                created_at=r.created_at,
                updated_at=r.updated_at,
                movie_title=movie.title if movie else None,
                movie_year=movie.year if movie else None,
                movie_genres=list(movie.genres or []) if movie else [],
                poster_url=movie.poster_path if movie else None,
            )
        )
    return result


@router.put("/ratings/{movie_id}", response_model=RatingRead)
def upsert_rating(
    movie_id: int,
    body: RatingValueBody,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    movie: Movie | None = db.get(Movie, movie_id)
    if movie is None:
        raise AppError(404, NOT_FOUND, f"Movie {movie_id} not found")

    rating: Rating | None = db.scalar(
        select(Rating).where(
            Rating.user_id == current_user.id, Rating.movie_id == movie_id
        )
    )
    now = datetime.now(timezone.utc)
    if rating is None:
        rating = Rating(
            user_id=current_user.id,
            movie_id=movie_id,
            value=body.value,
        )
        db.add(rating)
    else:
        rating.value = body.value
        rating.updated_at = now

    # Log interaction
    db.add(
        Interaction(user_id=current_user.id, movie_id=movie_id, type="rate", value=body.value)
    )
    db.commit()
    db.refresh(rating)
    return rating


@router.delete("/ratings/{movie_id}", status_code=204)
def delete_rating(
    movie_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rating: Rating | None = db.scalar(
        select(Rating).where(
            Rating.user_id == current_user.id, Rating.movie_id == movie_id
        )
    )
    if rating is None:
        raise AppError(404, NOT_FOUND, "Rating not found")
    db.delete(rating)
    db.commit()
