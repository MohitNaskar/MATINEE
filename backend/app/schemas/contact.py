"""Contact form schemas. Includes a honeypot field that must be empty."""
import uuid
from datetime import datetime
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ContactCreate(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    email: EmailStr
    topic: Annotated[str, Field(min_length=1, max_length=50)]
    message: Annotated[str, Field(min_length=1, max_length=5000)]
    # Honeypot — bots fill this; humans leave it blank
    website: Annotated[Optional[str], Field(default="")] = ""

    @field_validator("website")
    @classmethod
    def honeypot_must_be_empty(cls, v: Optional[str]) -> Optional[str]:
        if v:
            raise ValueError("Bot detected")
        return v


class ContactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    topic: str
    message: str
    created_at: datetime
