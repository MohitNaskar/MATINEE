"""Application configuration from environment variables."""
import os

ENV: str = os.environ.get("ENV", "dev")
DATABASE_URL: str = os.environ.get("DATABASE_URL", "sqlite:///./dev.db")
ALLOWED_ORIGINS: list[str] = [
    o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()
]
SESSION_COOKIE_SECURE: bool = ENV == "prod"
IS_DEV: bool = ENV == "dev"
SESSION_TTL_DAYS: int = int(os.environ.get("SESSION_TTL_DAYS", "30"))

# TMDB enrichment (batch script only — never called during user requests)
TMDB_READ_TOKEN: str = os.environ.get("TMDB_READ_TOKEN", "")
TMDB_IMAGE_BASE: str = os.environ.get("TMDB_IMAGE_BASE", "https://image.tmdb.org/t/p/")
POSTER_SIZE: str = os.environ.get("POSTER_SIZE", "w342")

# ML recommendation bundle — default resolves relative to this file so it works
# regardless of the working directory when the server starts.
_ML_BUNDLE_DEFAULT = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "ml", "artifacts", "v1")
)
ML_BUNDLE_DIR: str = os.environ.get("ML_BUNDLE_DIR", _ML_BUNDLE_DEFAULT)
