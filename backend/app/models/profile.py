"""User profile — one-to-one with users."""
import uuid
from typing import Optional

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON
from sqlalchemy import Uuid

from app.db.base import Base
from app.constants import AGE_GROUPS, GENDER_CHOICES, OCCUPATIONS

_AGE_GROUP_CHECK = "age_group IN ({})".format(
    ", ".join(f"'{v}'" for v in AGE_GROUPS)
)
_GENDER_CHECK = "gender IS NULL OR gender IN ({})".format(
    ", ".join(f"'{v}'" for v in GENDER_CHOICES)
)
_OCCUPATION_CHECK = "occupation IS NULL OR occupation IN ({})".format(
    ", ".join(f"'{v}'" for v in OCCUPATIONS)
)


class Profile(Base):
    __tablename__ = "profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    age_group: Mapped[str] = mapped_column(String(20), nullable=False)
    gender: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    occupation: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    genres: Mapped[Optional[list]] = mapped_column(
        JSON().with_variant(ARRAY(Text), "postgresql"),
        nullable=True,
    )
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="profile")  # noqa: F821

    __table_args__ = (
        CheckConstraint(_AGE_GROUP_CHECK, name="age_group"),
        CheckConstraint(_GENDER_CHECK, name="gender"),
        CheckConstraint(_OCCUPATION_CHECK, name="occupation"),
    )
