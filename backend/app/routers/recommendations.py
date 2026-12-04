"""Recommendation routes."""
from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas.recommendation import RecommendationMovie, RecommendationsResponse
from app.services.recommender import Recommender, get_recommender

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("", response_model=RecommendationsResponse)
def get_recommendations(
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    recommender: Recommender = Depends(get_recommender),
):
    """Return personalised recommendations.

    Degrades gracefully if the recommender raises: returns an empty well-formed
    response and logs the error rather than propagating a 500.
    """
    try:
        return recommender.recommend(db, current_user, limit)
    except Exception as exc:  # noqa: BLE001
        logger.error("Recommender.recommend failed for user %s: %s", current_user.id, exc)
        stub = RecommendationMovie(id=0, title="Recommendations unavailable", score=0.0, reason="")
        return RecommendationsResponse(top_pick=stub, ranked=[], sections=[])
