"""User schemas."""
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.constants import USERNAME_REGEX, validate_password


class UserCreate(BaseModel):
    display_name: Annotated[str, Field(min_length=1, max_length=50)]
    username: Annotated[str, Field(min_length=3, max_length=30)]
    email: EmailStr
    password: Annotated[str, Field(min_length=8, max_length=128)]

    @field_validator("username")
    @classmethod
    def username_format(cls, v: str) -> str:
        if not USERNAME_REGEX.match(v):
            raise ValueError(
                "Username may only contain lowercase letters, digits, and underscores (3-30 chars)"
            )
        return v

    @field_validator("password")
    @classmethod
    def password_policy(cls, v: str) -> str:
        errors = validate_password(v)
        if errors:
            raise ValueError("; ".join(errors))
        return v


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    username: str
    email: str
    profile_complete: bool
    created_at: datetime
    # password_hash is intentionally excluded
