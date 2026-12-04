"""Append-only event log for implicit feedback and model training."""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Integer,
    SmallInteger, String, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Uuid

from app.db.base import Base
from app.constants import INTERACTION_TYPES

_TYPE_CHECK = "type IN ({})".format(
    ", ".join(f"'{t}'" for t in INTERACTION_TYPES)
)


class Interaction(Base):
    __tablename__ = "interactions"

    # BigInteger on Postgres, Integer on SQLite (INTEGER PRIMARY KEY enables native rowid autoincrement)
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    movie_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("movies.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    value: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="interactions")  # noqa: F821
    movie: Mapped["Movie"] = relationship("Movie", back_populates="interactions")  # noqa: F821

    __table_args__ = (
        CheckConstraint(_TYPE_CHECK, name="type"),
        Index("ix_interactions_user_created", "user_id", "created_at"),
        Index("ix_interactions_movie_type", "movie_id", "type"),
    )
