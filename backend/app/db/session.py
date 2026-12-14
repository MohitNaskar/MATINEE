"""Engine, session factory, and FastAPI dependency."""
import os
from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

_DATABASE_URL: str = os.environ.get("DATABASE_URL", "sqlite:///./dev.db")

# Render (and older Heroku-style) gives postgres:// — SQLAlchemy 2 requires postgresql://
if _DATABASE_URL.startswith("postgres://"):
    _DATABASE_URL = _DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
elif _DATABASE_URL.startswith("postgresql://") and "+psycopg2" not in _DATABASE_URL:
    _DATABASE_URL = _DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

_connect_args: dict = {}
if _DATABASE_URL.startswith("sqlite"):
    _connect_args["check_same_thread"] = False
    engine = create_engine(
        _DATABASE_URL,
        connect_args=_connect_args,
        pool_pre_ping=True,
    )
else:
    # Postgres (Neon free tier): cap pool to stay under the 5-connection limit;
    # recycle connections before Neon's 5-min idle suspend closes them;
    # connect_timeout gives Neon time to wake from suspension (~1-3 s).
    engine = create_engine(
        _DATABASE_URL,
        connect_args={"connect_timeout": 10},
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        pool_recycle=240,
    )

# Enable foreign-key enforcement on every SQLite connection.
if _DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: object, _: object) -> None:  # type: ignore[type-arg]
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
