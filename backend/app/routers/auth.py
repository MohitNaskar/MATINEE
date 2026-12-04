"""Auth routes: signup, login, logout, me."""
from __future__ import annotations

from pydantic import BaseModel, EmailStr
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_current_user
from app.errors import AppError, CONFLICT, INVALID_CREDENTIALS
from app.models import User
from app.schemas import UserCreate, UserRead
from app.security import hash_password, verify_dummy, verify_password, needs_rehash
from app.services.session_service import create_session, delete_session, SESSION_DURATION_DAYS

router = APIRouter(prefix="/auth", tags=["auth"])

_COOKIE = "matinee_session"
_SAMESITE = "lax"


class LoginPayload(BaseModel):
    email: EmailStr
    password: str


def _set_session_cookie(response: Response, raw_token: str, secure: bool) -> None:
    response.set_cookie(
        key=_COOKIE,
        value=raw_token,
        httponly=True,
        samesite=_SAMESITE,
        secure=secure,
        max_age=SESSION_DURATION_DAYS * 86400,
        path="/",
    )


@router.post("/signup", response_model=UserRead, status_code=201)
def signup(payload: UserCreate, request: Request, response: Response, db: Session = Depends(get_db)):
    from app import config

    existing_email = db.scalar(
        select(User).where(func.lower(User.email) == payload.email.lower())
    )
    if existing_email:
        raise AppError(409, CONFLICT, "Email already registered", {"email": "Already in use"})

    existing_username = db.scalar(
        select(User).where(func.lower(User.username) == payload.username.lower())
    )
    if existing_username:
        raise AppError(409, CONFLICT, "Username taken", {"username": "Already in use"})

    user = User(
        display_name=payload.display_name,
        username=payload.username.lower(),
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    raw_token = create_session(db, user.id, request.headers.get("User-Agent"))
    _set_session_cookie(response, raw_token, config.SESSION_COOKIE_SECURE)
    return user


@router.post("/login", response_model=UserRead)
def login(payload: LoginPayload, request: Request, response: Response, db: Session = Depends(get_db)):
    from app import config

    user: User | None = db.scalar(
        select(User).where(func.lower(User.email) == payload.email.lower())
    )
    if user is None:
        verify_dummy()
        raise AppError(401, INVALID_CREDENTIALS, "Invalid email or password")

    if not verify_password(payload.password, user.password_hash):
        raise AppError(401, INVALID_CREDENTIALS, "Invalid email or password")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
        db.commit()

    raw_token = create_session(db, user.id, request.headers.get("User-Agent"))
    _set_session_cookie(response, raw_token, config.SESSION_COOKIE_SECURE)
    return user


@router.delete("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(_COOKIE)
    if raw:
        delete_session(db, raw)
    response.delete_cookie(_COOKIE, path="/", samesite=_SAMESITE)


@router.get("/me", response_model=UserRead)
def me(current_user: User = Depends(get_current_user)):
    return current_user
