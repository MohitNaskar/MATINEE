"""Profile routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import Movie, Profile, ProfileFavourite, User
from app.schemas import ProfileUpdate
from app.schemas.profile_full import ProfileFull

router = APIRouter(prefix="/users/me/profile", tags=["profile"])


def _build_profile_full(profile: Profile, db: Session) -> ProfileFull:
    fav_ids = [
        pf.movie_id
        for pf in db.scalars(
            select(ProfileFavourite).where(ProfileFavourite.user_id == profile.user_id)
        ).all()
    ]
    return ProfileFull(
        user_id=profile.user_id,
        age_group=profile.age_group,
        gender=profile.gender,
        occupation=profile.occupation,
        genres=profile.genres,
        description=profile.description,
        favourite_movie_ids=fav_ids,
    )


@router.get("", response_model=ProfileFull)
def get_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile: Profile | None = db.scalar(
        select(Profile).where(Profile.user_id == current_user.id)
    )
    if profile is None:
        # Return empty profile
        return ProfileFull(
            user_id=current_user.id,
            age_group="",
            favourite_movie_ids=[],
        )
    return _build_profile_full(profile, db)


@router.put("", response_model=ProfileFull)
def upsert_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Validate favourite_movie_ids exist
    for mid in payload.favourite_movie_ids:
        movie = db.get(Movie, mid)
        if movie is None:
            from app.errors import AppError, NOT_FOUND
            raise AppError(404, NOT_FOUND, f"Movie {mid} not found")

    profile: Profile | None = db.scalar(
        select(Profile).where(Profile.user_id == current_user.id)
    )
    if profile is None:
        profile = Profile(user_id=current_user.id)
        db.add(profile)

    profile.age_group = payload.age_group
    profile.gender = payload.gender
    profile.occupation = payload.occupation
    profile.genres = payload.genres
    profile.description = payload.description

    # Replace favourites
    db.execute(
        __import__("sqlalchemy", fromlist=["delete"]).delete(ProfileFavourite).where(
            ProfileFavourite.user_id == current_user.id
        )
    )
    for mid in payload.favourite_movie_ids:
        db.add(ProfileFavourite(user_id=current_user.id, movie_id=mid))

    # Mark profile complete when age_group is set
    current_user.profile_complete = bool(payload.age_group)
    db.commit()
    db.refresh(profile)

    return _build_profile_full(profile, db)
