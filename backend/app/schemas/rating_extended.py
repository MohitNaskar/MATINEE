"""Rating with embedded movie details for the user's ratings list."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class RatingWithMovie(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    movie_id: int
    value: int
    created_at: datetime
    updated_at: datetime

    # Populated from the joined Movie
    movie_title: Optional[str] = None
    movie_year: Optional[int] = None
    movie_genres: list[str] = []
    poster_url: Optional[str] = None
