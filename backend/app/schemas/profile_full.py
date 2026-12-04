"""Full profile response including favourite_movie_ids."""
from __future__ import annotations

import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict


class ProfileFull(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    age_group: str
    gender: Optional[str] = None
    occupation: Optional[str] = None
    genres: Optional[list[str]] = None
    description: Optional[str] = None
    favourite_movie_ids: list[int] = []
