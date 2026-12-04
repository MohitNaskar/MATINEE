"""Rating schemas."""
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class RatingUpsert(BaseModel):
    movie_id: int
    value: Annotated[int, Field(ge=1, le=5)]


class RatingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    movie_id: int
    value: int
    created_at: datetime
    updated_at: datetime
