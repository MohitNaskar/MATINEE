"""Profile schemas."""
import uuid
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.constants import AGE_GROUPS, GENDER_CHOICES, ML1M_GENRES, OCCUPATIONS


class ProfileUpdate(BaseModel):
    age_group: Annotated[str, Field()]
    gender: Optional[str] = None
    occupation: Optional[str] = None
    genres: Annotated[list[str], Field(max_length=12)] = []
    favourite_movie_ids: Annotated[list[int], Field(max_length=5)] = []
    description: Annotated[Optional[str], Field(max_length=500)] = None

    @field_validator("age_group")
    @classmethod
    def valid_age_group(cls, v: str) -> str:
        if v not in AGE_GROUPS:
            raise ValueError(f"age_group must be one of: {', '.join(AGE_GROUPS)}")
        return v

    @field_validator("gender")
    @classmethod
    def valid_gender(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in GENDER_CHOICES:
            raise ValueError(f"gender must be one of: {', '.join(GENDER_CHOICES)}")
        return v

    @field_validator("occupation")
    @classmethod
    def valid_occupation(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in OCCUPATIONS:
            raise ValueError(f"occupation must be one of the 21 MovieLens labels")
        return v

    @field_validator("genres")
    @classmethod
    def valid_genres(cls, v: list[str]) -> list[str]:
        unknown = [g for g in v if g not in ML1M_GENRES]
        if unknown:
            raise ValueError(f"Unknown genres: {unknown}. Valid: {ML1M_GENRES}")
        return v

    @field_validator("favourite_movie_ids")
    @classmethod
    def max_favourites(cls, v: list[int]) -> list[int]:
        if len(v) > 5:
            raise ValueError("A profile may have at most 5 favourite movies")
        return v


class ProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    age_group: str
    gender: Optional[str]
    occupation: Optional[str]
    genres: Optional[list[str]]
    description: Optional[str]
