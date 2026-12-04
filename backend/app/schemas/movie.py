"""Movie schemas."""
from typing import Optional

from pydantic import BaseModel, ConfigDict, model_validator

from app import config


def _build_poster_url(poster_path: Optional[str]) -> Optional[str]:
    if not poster_path:
        return None
    base = config.TMDB_IMAGE_BASE.rstrip("/")
    return f"{base}/{config.POSTER_SIZE}{poster_path}"


class MovieSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    year: Optional[int] = None
    genres: Optional[list[str]] = None
    poster_path: Optional[str] = None
    poster_url: Optional[str] = None

    @model_validator(mode="after")
    def _set_poster_url(self) -> "MovieSummary":
        if self.poster_url is None and self.poster_path is not None:
            self.poster_url = _build_poster_url(self.poster_path)
        return self


class MovieRead(MovieSummary):
    plot: Optional[str] = None
    imdb_id: Optional[str] = None
    tmdb_id: Optional[int] = None
    # Populated by the router when a user is authenticated
    user_rating: Optional[int] = None
    in_watchlist: Optional[bool] = None
