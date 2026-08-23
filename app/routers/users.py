from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, desc
from typing import List, Optional
from app.database import get_db
from app.models.user import User, Follow
from app.schemas.user import UserUpdate, UserResponse, UserPublic, UserPrivacy
from app.services.auth import get_current_user
from app.services.encryption import encryption_service

router = APIRouter(prefix="/api/users", tags=["users"])


def get_follow_counts(db: Session, user_id: str) -> tuple:
    """Get followers and following counts for a user."""
    followers_count = db.query(Follow).filter(Follow.following_id == user_id).count()
    following_count = db.query(Follow).filter(Follow.follower_id == user_id).count()
    return followers_count, following_count


def is_following(db: Session, follower_id: str, following_id: str) -> bool:
    """Check if follower_id is following following_id."""
    return db.query(Follow).filter(
        and_(
            Follow.follower_id == follower_id,
            Follow.following_id == following_id
        )
    ).first() is not None


@router.get("/me", response_model=UserResponse)
def get_my_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get current user's profile."""
    followers_count, following_count = get_follow_counts(db, current_user.id)
    
    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,  # Decrypt for self
        display_name=current_user.display_name,
        bio=current_user.bio,
        avatar_url=current_user.avatar_url,
        is_anonymous=current_user.is_anonymous,
        privacy_level=current_user.privacy_level,
        reputation=current_user.reputation,
        created_at=current_user.created_at,
        followers_count=followers_count,
        following_count=following_count,
        is_following=False
    )


@router.put("/me", response_model=UserResponse)
def update_my_profile(
    user_data: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update current user's profile."""
    if user_data.display_name is not None:
        current_user.display_name = user_data.display_name
    if user_data.bio is not None:
        current_user.bio = user_data.bio
    if user_data.avatar_url is not None:
        current_user.avatar_url = user_data.avatar_url
    
    db.commit()
    db.refresh(current_user)
    
    followers_count, following_count = get_follow_counts(db, current_user.id)
    
    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        display_name=current_user.display_name,
        bio=current_user.bio,
        avatar_url=current_user.avatar_url,
        is_anonymous=current_user.is_anonymous,
        privacy_level=current_user.privacy_level,
        reputation=current_user.reputation,
        created_at=current_user.created_at,
        followers_count=followers_count,
        following_count=following_count,
        is_following=False
    )


@router.put("/me/privacy", response_model=UserResponse)
def update_privacy_settings(
    privacy_data: UserPrivacy,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update privacy settings."""
    current_user.privacy_level = privacy_data.privacy_level.value
    current_user.encryption_enabled = privacy_data.encryption_enabled
    current_user.email_notifications = privacy_data.email_notifications
    current_user.is_anonymous = privacy_data.is_anonymous
    
    db.commit()
    db.refresh(current_user)
    
    followers_count, following_count = get_follow_counts(db, current_user.id)
    
    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        display_name=current_user.display_name,
        bio=current_user.bio,
        avatar_url=current_user.avatar_url,
        is_anonymous=current_user.is_anonymous,
        privacy_level=current_user.privacy_level,
        reputation=current_user.reputation,
        created_at=current_user.created_at,
        followers_count=followers_count,
        following_count=following_count,
        is_following=False
    )


@router.get("/search", response_model=List[UserPublic])
def search_users(
    q: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Search users by username or display name."""
    users = db.query(User).filter(
        and_(
            User.privacy_level != "anonymous",
            or_(
                User.username.ilike(f"%{q}%"),
                User.display_name.ilike(f"%{q}%")
            )
        )
    ).limit(limit).all()
    
    results = []
    for user in users:
        results.append(UserPublic(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            bio=user.bio[:100] if user.bio else None,
            avatar_url=user.avatar_url,
            is_anonymous=user.is_anonymous,
            privacy_level=user.privacy_level,
            reputation=user.reputation,
            created_at=user.created_at
        ))
    
    return results


@router.get("/{username}", response_model=UserPublic)
def get_user_profile(
    username: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a user's public profile."""
    user = db.query(User).filter(User.username == username).first()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Check privacy settings
    if user.privacy_level == "hidden" and user.id != current_user.id:
        raise HTTPException(status_code=403, detail="This profile is hidden")
    
    followers_count, following_count = get_follow_counts(db, user.id)
    is_following_user = is_following(db, current_user.id, user.id)
    
    return UserPublic(
        id=user.id,
        username=user.username,
        display_name=user.display_name if not user.is_anonymous else None,
        bio=user.bio if not user.is_anonymous else None,
        avatar_url=user.avatar_url,
        is_anonymous=user.is_anonymous,
        privacy_level=user.privacy_level,
        reputation=user.reputation,
        created_at=user.created_at
    )


@router.post("/{user_id}/follow")
def follow_user(
    user_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Follow a user."""
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot follow yourself")
    
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Check if already following
    existing = db.query(Follow).filter(
        and_(
            Follow.follower_id == current_user.id,
            Follow.following_id == user_id
        )
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="Already following this user")
    
    follow = Follow(follower_id=current_user.id, following_id=user_id)
    db.add(follow)
    
    # Update reputation
    target_user.reputation += 1
    
    db.commit()
    
    return {"message": "Successfully followed user"}


@router.delete("/{user_id}/follow")
def unfollow_user(
    user_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Unfollow a user."""
    follow = db.query(Follow).filter(
        and_(
            Follow.follower_id == current_user.id,
            Follow.following_id == user_id
        )
    ).first()
    
    if not follow:
        raise HTTPException(status_code=400, detail="Not following this user")
    
    db.delete(follow)
    db.commit()
    
    return {"message": "Successfully unfollowed user"}


@router.get("/me/followers", response_model=List[UserPublic])
def get_my_followers(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get list of followers."""
    follows = db.query(Follow).filter(
        Follow.following_id == current_user.id
    ).offset(offset).limit(limit).all()
    
    results = []
    for follow in follows:
        user = db.query(User).filter(User.id == follow.follower_id).first()
        if user:
            results.append(UserPublic(
                id=user.id,
                username=user.username,
                display_name=user.display_name,
                bio=user.bio[:100] if user.bio else None,
                avatar_url=user.avatar_url,
                is_anonymous=user.is_anonymous,
                privacy_level=user.privacy_level,
                reputation=user.reputation,
                created_at=user.created_at
            ))
    
    return results


@router.get("/me/following", response_model=List[UserPublic])
def get_my_following(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get list of users being followed."""
    follows = db.query(Follow).filter(
        Follow.follower_id == current_user.id
    ).offset(offset).limit(limit).all()
    
    results = []
    for follow in follows:
        user = db.query(User).filter(User.id == follow.following_id).first()
        if user:
            results.append(UserPublic(
                id=user.id,
                username=user.username,
                display_name=user.display_name,
                bio=user.bio[:100] if user.bio else None,
                avatar_url=user.avatar_url,
                is_anonymous=user.is_anonymous,
                privacy_level=user.privacy_level,
                reputation=user.reputation,
                created_at=user.created_at
            ))
    
    return results
