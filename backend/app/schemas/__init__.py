from app.schemas.movie import MovieSummary, MovieRead
from app.schemas.user import UserCreate, UserRead
from app.schemas.profile import ProfileUpdate, ProfileRead
from app.schemas.rating import RatingUpsert, RatingRead
from app.schemas.interaction import InteractionCreate, InteractionRead
from app.schemas.contact import ContactCreate, ContactRead
from app.schemas.recommendation import RecommendationItem, RecommendationMovie, RecommendationSection, RecommendationsResponse
from app.schemas.rating_extended import RatingWithMovie
from app.schemas.profile_full import ProfileFull

__all__ = [
    "MovieSummary", "MovieRead",
    "UserCreate", "UserRead",
    "ProfileUpdate", "ProfileRead",
    "RatingUpsert", "RatingRead",
    "InteractionCreate", "InteractionRead",
    "ContactCreate", "ContactRead",
    "RecommendationItem",
    "RecommendationMovie",
    "RecommendationSection",
    "RecommendationsResponse",
    "RatingWithMovie",
    "ProfileFull",
]
