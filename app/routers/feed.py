from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List
from app.database import get_db
from app.models.user import User
from app.services.auth import get_current_user, get_current_user_optional
from app.services.recommendations import RecommendationService

router = APIRouter(prefix="/api/feed", tags=["feed"])


@router.get("")
def get_feed(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    """Get personalized feed with capsules, polls, and posts."""
    user_id = current_user.id if current_user else None
    feed = RecommendationService.get_user_feed(db, user_id, limit, offset)
    return {"items": feed, "total": len(feed)}


@router.get("/capsules")
def get_capsules_feed(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    """Get feed of unlocked time capsules."""
    user_id = current_user.id if current_user else None
    capsules = RecommendationService.get_unlocked_capsules_feed(db, user_id, limit, offset)
    return {"items": capsules, "total": len(capsules)}


@router.get("/polls")
def get_polls_feed(
    limit: int = Query(10, ge=1, le=50),
    current_user: User = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    """Get feed of active prediction polls."""
    user_id = current_user.id if current_user else None
    polls = RecommendationService.get_active_polls(db, user_id, limit)
    return {"items": polls, "total": len(polls)}


@router.get("/recommendations/users")
def get_user_recommendations(
    limit: int = Query(10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get recommended users to follow."""
    users = RecommendationService.get_recommended_users(db, current_user.id, limit)
    return {"items": users, "total": len(users)}
