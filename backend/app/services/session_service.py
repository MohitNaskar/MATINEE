"""Session lifecycle helpers."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import UserSession
from app.security import create_session_token

SESSION_DURATION_DAYS = 30


def create_session(db: Session, user_id: uuid.UUID, user_agent: str | None = None) -> str:
    """Create a new session row; return the raw (un-hashed) token for the cookie."""
    raw_token, token_hash = create_session_token()
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_DURATION_DAYS)
    session_row = UserSession(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=expires_at,
        user_agent=user_agent,
    )
    db.add(session_row)
    db.commit()
    return raw_token


def delete_session(db: Session, raw_token: str) -> None:
    """Delete the session for the given raw token (best-effort)."""
    from app.security import hash_token
    token_hash = hash_token(raw_token)
    db.execute(
        delete(UserSession).where(UserSession.token_hash == token_hash)
    )
    db.commit()


def cleanup_expired(db: Session) -> int:
    """Delete all expired sessions; return the number of rows removed."""
    now = datetime.now(timezone.utc)
    result = db.execute(
        delete(UserSession).where(UserSession.expires_at < now)
    )
    db.commit()
    return result.rowcount
