"""Movie catalogue table."""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base


class Movie(Base):
    __tablename__ = "movies"

    # Primary key equals the MovieLens movie_id — NOT autoincrement.
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # JSON on SQLite, text[] on Postgres
    genres: Mapped[Optional[list]] = mapped_column(
        JSON().with_variant(ARRAY(Text), "postgresql"),
        nullable=True,
    )
    plot: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    poster_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    imdb_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    tmdb_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, unique=True)
    # TMDB enrichment tracking — set by scripts/enrich_tmdb.py
    tmdb_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    tmdb_checked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    ratings: Mapped[list["Rating"]] = relationship(  # noqa: F821
        "Rating", back_populates="movie", cascade="all, delete-orphan"
    )
    interactions: Mapped[list["Interaction"]] = relationship(  # noqa: F821
        "Interaction", back_populates="movie", cascade="all, delete-orphan"
    )
    watchlist_entries: Mapped[list["Watchlist"]] = relationship(  # noqa: F821
        "Watchlist", back_populates="movie", cascade="all, delete-orphan"
    )
    favourited_by: Mapped[list["ProfileFavourite"]] = relationship(  # noqa: F821
        "ProfileFavourite", back_populates="movie", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_movies_year", "year"),
        # GIN index on genres is Postgres-only — defined in the Alembic migration
        # with an `if_exists` dialect guard rather than here, so SQLite stays clean.
    )
