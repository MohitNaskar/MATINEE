"""Interaction log routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_current_user
from app.errors import AppError, NOT_FOUND
from app.models import Interaction, Movie, User
from app.schemas import InteractionCreate, InteractionRead

router = APIRouter(prefix="/interactions", tags=["interactions"])


@router.post("", response_model=InteractionRead, status_code=201)
def log_interaction(
    payload: InteractionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    movie: Movie | None = db.get(Movie, payload.movie_id)
    if movie is None:
        raise AppError(404, NOT_FOUND, f"Movie {payload.movie_id} not found")

    interaction = Interaction(
        user_id=current_user.id,
        movie_id=payload.movie_id,
        type=payload.type,
        value=payload.value,
    )
    db.add(interaction)
    db.commit()
    db.refresh(interaction)
    return interaction
