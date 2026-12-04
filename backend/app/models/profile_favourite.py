"""Profile favourite movies — max 5 per user, enforced in the service layer."""
import uuid

from sqlalchemy import ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Uuid

from app.db.base import Base


class ProfileFavourite(Base):
    __tablename__ = "profile_favourites"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    movie_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("movies.id", ondelete="CASCADE"),
        primary_key=True,
    )

    user: Mapped["User"] = relationship("User", back_populates="favourites")  # noqa: F821
    movie: Mapped["Movie"] = relationship("Movie", back_populates="favourited_by")  # noqa: F821
