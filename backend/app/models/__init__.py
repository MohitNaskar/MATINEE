"""Import all models so SQLAlchemy's mapper registry is complete before Alembic runs."""
from app.models.movie import Movie
from app.models.user import User
from app.models.profile import Profile
from app.models.profile_favourite import ProfileFavourite
from app.models.rating import Rating
from app.models.interaction import Interaction
from app.models.watchlist import Watchlist
from app.models.session import UserSession
from app.models.contact import ContactMessage

__all__ = [
    "Movie",
    "User",
    "Profile",
    "ProfileFavourite",
    "Rating",
    "Interaction",
    "Watchlist",
    "UserSession",
    "ContactMessage",
]
