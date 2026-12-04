"""FastAPI dependencies: auth, optional auth."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.errors import AppError, NOT_AUTHENTICATED
from app.models import User, UserSession
from app.security import hash_token


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Read the matinee_session cookie and return the authenticated User.

    Raises AppError 401 if the cookie is missing, the session is not found,
    or the session has expired.
    """
    raw = request.cookies.get("matinee_session")
    if not raw:
        raise AppError(401, NOT_AUTHENTICATED, "Not authenticated")

    token_hash = hash_token(raw)
    session_row: UserSession | None = db.scalar(
        select(UserSession).where(UserSession.token_hash == token_hash)
    )
    if session_row is None:
        raise AppError(401, NOT_AUTHENTICATED, "Session not found")

    now = datetime.now(timezone.utc)
    if session_row.expires_at.replace(tzinfo=timezone.utc) < now:
        raise AppError(401, NOT_AUTHENTICATED, "Session expired")

    # Update last_used_at without a full model reload
    session_row.last_used_at = now
    db.commit()

    user: User | None = db.get(User, session_row.user_id)
    if user is None:
        raise AppError(401, NOT_AUTHENTICATED, "User not found")

    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """Like get_current_user but returns None instead of raising."""
    try:
        return get_current_user(request, db)
    except AppError:
        return None
