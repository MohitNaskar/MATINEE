"""Interaction schemas."""
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator

from app.constants import INTERACTION_TYPES


class InteractionCreate(BaseModel):
    movie_id: int
    type: str
    value: Optional[int] = None

    @field_validator("type")
    @classmethod
    def valid_type(cls, v: str) -> str:
        if v not in INTERACTION_TYPES:
            raise ValueError(f"type must be one of: {', '.join(INTERACTION_TYPES)}")
        return v


class InteractionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: uuid.UUID
    movie_id: int
    type: str
    value: Optional[int]
    created_at: datetime
