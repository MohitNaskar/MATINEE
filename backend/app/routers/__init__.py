from app.routers.health import router as health_router
from app.routers.auth import router as auth_router
from app.routers.users import router as users_router
from app.routers.profile import router as profile_router
from app.routers.movies import router as movies_router
from app.routers.ratings import router as ratings_router
from app.routers.interactions import router as interactions_router
from app.routers.recommendations import router as recommendations_router
from app.routers.contact import router as contact_router
from app.routers.watchlist import router as watchlist_router

__all__ = [
    "health_router",
    "auth_router",
    "users_router",
    "profile_router",
    "movies_router",
    "ratings_router",
    "interactions_router",
    "recommendations_router",
    "contact_router",
    "watchlist_router",
]
