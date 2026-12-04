"""User account management routes."""
from __future__ import annotations

from typing import Annotated, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.constants import USERNAME_REGEX, validate_password
from app.db.session import get_db
from app.dependencies import get_current_user
from app.errors import AppError, CONFLICT, INVALID_CREDENTIALS
from app.models import Interaction, Profile, ProfileFavourite, Rating, User, Watchlist
from app.schemas import UserRead
from app.security import hash_password, verify_password

router = APIRouter(prefix="/users", tags=["users"])


class UserPatch(BaseModel):
    display_name: Annotated[Optional[str], Field(min_length=1, max_length=50)] = None
    username: Annotated[Optional[str], Field(min_length=3, max_length=30)] = None
    email: Optional[EmailStr] = None
    current_password: Optional[str] = None
    new_password: Optional[str] = None

    @field_validator("username")
    @classmethod
    def username_format(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not USERNAME_REGEX.match(v):
            raise ValueError("Username may only contain lowercase letters, digits, and underscores (3-30 chars)")
        return v

    @field_validator("new_password")
    @classmethod
    def new_password_policy(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        errors = validate_password(v)
        if errors:
            raise ValueError("; ".join(errors))
        return v


class ConfirmDelete(BaseModel):
    username: str
    password: str


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserRead)
def patch_me(
    payload: UserPatch,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.display_name is not None:
        current_user.display_name = payload.display_name

    if payload.username is not None and payload.username.lower() != current_user.username:
        conflict = db.scalar(
            select(User).where(
                func.lower(User.username) == payload.username.lower(),
                User.id != current_user.id,
            )
        )
        if conflict:
            raise AppError(409, CONFLICT, "Username taken", {"username": "Already in use"})
        current_user.username = payload.username.lower()

    if payload.email is not None and payload.email.lower() != current_user.email:
        conflict = db.scalar(
            select(User).where(
                func.lower(User.email) == payload.email.lower(),
                User.id != current_user.id,
            )
        )
        if conflict:
            raise AppError(409, CONFLICT, "Email already in use", {"email": "Already in use"})
        current_user.email = payload.email.lower()

    if payload.new_password is not None:
        if not payload.current_password:
            raise AppError(400, "validation_error", "current_password is required to set a new password")
        if not verify_password(payload.current_password, current_user.password_hash):
            raise AppError(401, INVALID_CREDENTIALS, "Current password is incorrect")
        current_user.password_hash = hash_password(payload.new_password)

    db.commit()
    db.refresh(current_user)
    return current_user


@router.delete("/me", status_code=204)
def delete_me(
    payload: ConfirmDelete,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.username.lower() != current_user.username:
        raise AppError(400, "validation_error", "Username does not match", {"username": "Does not match your account"})
    if not verify_password(payload.password, current_user.password_hash):
        raise AppError(401, INVALID_CREDENTIALS, "Incorrect password")
    db.delete(current_user)
    db.commit()


@router.get("/me/export")
def export_my_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile: Profile | None = db.scalar(select(Profile).where(Profile.user_id == current_user.id))
    ratings = db.scalars(select(Rating).where(Rating.user_id == current_user.id)).all()
    watchlist = db.scalars(select(Watchlist).where(Watchlist.user_id == current_user.id)).all()
    interactions = db.scalars(select(Interaction).where(Interaction.user_id == current_user.id)).all()
    favourites = db.scalars(select(ProfileFavourite).where(ProfileFavourite.user_id == current_user.id)).all()

    return {
        "user": {
            "id": str(current_user.id),
            "display_name": current_user.display_name,
            "username": current_user.username,
            "email": current_user.email,
            "created_at": current_user.created_at.isoformat(),
        },
        "profile": {
            "age_group": profile.age_group if profile else None,
            "gender": profile.gender if profile else None,
            "occupation": profile.occupation if profile else None,
            "genres": list(profile.genres or []) if profile else [],
            "description": profile.description if profile else None,
            "favourite_movie_ids": [f.movie_id for f in favourites],
        },
        "ratings": [
            {"movie_id": r.movie_id, "value": r.value, "created_at": r.created_at.isoformat(), "updated_at": r.updated_at.isoformat()}
            for r in ratings
        ],
        "watchlist": [{"movie_id": w.movie_id, "added_at": w.added_at.isoformat()} for w in watchlist],
        "interactions": [
            {"movie_id": i.movie_id, "type": i.type, "value": i.value, "created_at": i.created_at.isoformat()}
            for i in interactions
        ],
    }
