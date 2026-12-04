"""Recommendation response schemas matching the frontend contract.

Frontend types (src/api/types.ts):
  interface Recommendations { top_pick: Movie, ranked: Movie[], sections: Section[] }
  interface Section { title: string, reason_source: string, movies: Movie[] }
  interface Movie { id, title, year, genres[], poster_url?, score?, reason?, user_rating?, in_watchlist? }
"""
from typing import Optional
from pydantic import BaseModel


class RecommendationMovie(BaseModel):
    id: int
    title: str
    year: Optional[int] = None
    genres: list[str] = []
    poster_url: Optional[str] = None
    score: Optional[float] = None
    reason: Optional[str] = None
    user_rating: Optional[int] = None
    in_watchlist: Optional[bool] = None


class RecommendationSection(BaseModel):
    title: str
    reason_source: str
    movies: list[RecommendationMovie]


class RecommendationsResponse(BaseModel):
    top_pick: RecommendationMovie
    ranked: list[RecommendationMovie]
    sections: list[RecommendationSection]


# Keep the old flat item for internal use / backwards compat
class RecommendationItem(BaseModel):
    movie_id: int
    title: str
    year: Optional[int] = None
    genres: list[str] = []
    poster_url: Optional[str] = None
    score: float
    reason: str
