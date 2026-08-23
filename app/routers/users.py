"""Поиск и просмотр профилей — с жёстким соблюдением приватности."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..crypto import blind_index
from ..db import get_db
from ..models import User, Visibility
from ..schemas import UserPublic
from ..services.security import can_view_profile, get_optional_user, is_listable, public_profile

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/search", response_model=list[UserPublic])
def search_users(
    q: str = Query(min_length=2, max_length=64),
    limit: int = Query(default=10, le=50),
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[UserPublic]:
    """Поиск по handle или точному e-mail.

    Приватность: невидимые и «private» профили в выдачу не попадают;
    поиск по e-mail работает, только если пользователь его разрешил.
    """
    query = q.strip().lstrip("@").lower()
    results: list[User] = []

    if "@" in query and "." in query:
        found = db.scalar(select(User).where(User.email_index == blind_index(query)))
        if found and found.searchable_by_email and is_listable(found):
            results.append(found)
    else:
        stmt = (
            select(User)
            .where(
                User.handle.like(f"{query}%"),
                User.is_active.is_(True),
                User.visibility.in_([Visibility.PUBLIC, Visibility.CONTACTS]),
            )
            .order_by(User.handle)
            .limit(limit)
        )
        results = list(db.scalars(stmt))

    return [
        profile
        for profile in (public_profile(db, u, viewer) for u in results)
        if profile is not None
    ]


@router.get("/{handle}", response_model=UserPublic)
def get_user(
    handle: str,
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> UserPublic:
    user = db.scalar(select(User).where(User.handle == handle.strip().lstrip("@").lower()))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")

    # Невидимый профиль неотличим от несуществующего.
    if user.visibility == Visibility.INVISIBLE and (viewer is None or viewer.id != user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")

    if not can_view_profile(db, user, viewer):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Профиль закрыт настройками приватности")

    profile = public_profile(db, user, viewer)
    assert profile is not None
    return profile
