"""Лента рекомендаций, стена и посты."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..crypto import random_token
from ..db import get_db
from ..models import Poll, Post, User, Visibility
from ..schemas import FeedItem, FeedResponse, PostOut, WallPostCreate
from ..services.recommendations import build_feed, record_interaction
from ..services.security import can_view_profile, get_current_user, get_optional_user
from ..services.serializers import serialize_post

router = APIRouter(prefix="/api", tags=["feed"])


@router.get("/feed", response_model=FeedResponse)
def get_feed(
    limit: int = Query(default=20, le=50),
    offset: int = 0,
    topic: str | None = None,
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> FeedResponse:
    """Персональная лента: посты из прошлого, ранжированные рекомендациями."""
    items, total = build_feed(db, viewer, limit=limit, offset=offset, topic=topic)
    return FeedResponse(
        items=[
            FeedItem(post=serialize_post(db, post, viewer), score=round(score, 4), reasons=reasons)
            for post, score, reasons in items
        ],
        total=total,
    )


@router.post("/wall", response_model=PostOut, status_code=status.HTTP_201_CREATED)
def create_wall_post(
    payload: WallPostCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PostOut:
    """Публикация на стене прямо сейчас (без отложенной доставки)."""
    from ..routers.messages import attach_poll

    now = datetime.now(timezone.utc)
    is_anonymous = (
        payload.is_anonymous if payload.is_anonymous is not None else user.anonymous_by_default
    )
    post = Post(
        public_id=random_token(9),
        author_id=user.id,
        body_encrypted=payload.body,
        topic=(payload.topic or "").strip().lower() or None,
        is_anonymous=is_anonymous,
        written_at=now,
        published_at=now,
    )
    db.add(post)
    db.flush()

    if payload.poll:
        poll = attach_poll(
            db, payload.poll, author=user, message=None, is_anonymous=is_anonymous,
            topic=post.topic, default_closes_at=now + timedelta(days=7),
        )
        poll.post_id = post.id

    db.commit()
    db.refresh(post)
    return serialize_post(db, post, user)


@router.get("/posts/{public_id}", response_model=PostOut)
def get_post(
    public_id: str,
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> PostOut:
    post = db.scalar(
        select(Post)
        .options(selectinload(Post.author), selectinload(Post.poll).selectinload(Poll.options))
        .where(Post.public_id == public_id)
    )
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пост не найден")

    record_interaction(db, viewer, post, "view")
    return serialize_post(db, post, viewer)


@router.post("/posts/{public_id}/like", response_model=PostOut)
def like_post(
    public_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PostOut:
    post = db.scalar(select(Post).where(Post.public_id == public_id))
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пост не найден")
    record_interaction(db, user, post, "like", weight=3.0)
    db.refresh(post)
    return serialize_post(db, post, user)


@router.get("/wall/{handle}", response_model=list[PostOut])
def get_user_wall(
    handle: str,
    limit: int = Query(default=30, le=100),
    offset: int = 0,
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[PostOut]:
    """Стена пользователя — с учётом настроек приватности."""
    owner = db.scalar(select(User).where(User.handle == handle.strip().lstrip("@").lower()))
    if owner is None or not owner.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")

    is_owner = viewer is not None and viewer.id == owner.id
    if not is_owner:
        if owner.visibility == Visibility.INVISIBLE:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
        if not can_view_profile(db, owner, viewer):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Профиль закрыт")

    now = datetime.now(timezone.utc)
    stmt = (
        select(Post)
        .options(selectinload(Post.author), selectinload(Post.poll).selectinload(Poll.options))
        .where(Post.author_id == owner.id, Post.published_at <= now)
        .order_by(Post.published_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return [serialize_post(db, post, viewer) for post in db.scalars(stmt)]
