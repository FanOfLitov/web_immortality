"""Аутентификация, авторизация и правила видимости профилей."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..crypto import decode_access_token
from ..db import get_db
from ..models import Message, User, Visibility
from ..schemas import UserPublic

bearer_scheme = HTTPBearer(auto_error=False)

ANONYMOUS_PROFILE = UserPublic(
    handle="anonymous",
    display_name="Аноним",
    bio=None,
    visibility=Visibility.PRIVATE,
    is_anonymous=True,
)

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Недействительный или просроченный токен",
    headers={"WWW-Authenticate": "Bearer"},
)


def _token_from_request(
    request: Request, credentials: HTTPAuthorizationCredentials | None
) -> str | None:
    if credentials and credentials.scheme.lower() == "bearer":
        return credentials.credentials
    # Веб-интерфейс кладёт токен в httpOnly-cookie.
    return request.cookies.get("access_token")


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    token = _token_from_request(request, credentials)
    if not token:
        raise CREDENTIALS_ERROR

    payload = decode_access_token(token)
    if not payload:
        raise CREDENTIALS_ERROR

    try:
        user_id = int(payload.get("sub", ""))
    except (TypeError, ValueError):
        raise CREDENTIALS_ERROR from None

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise CREDENTIALS_ERROR
    # Смена пароля инвалидирует все ранее выданные токены.
    if payload.get("ver") != user.token_version:
        raise CREDENTIALS_ERROR

    user.last_seen_at = datetime.now(timezone.utc)
    db.commit()
    return user


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    try:
        return get_current_user(request, credentials, db)
    except HTTPException:
        return None


def has_contact(db: Session, a: User, b: User) -> bool:
    """Есть ли между пользователями переписка (в любую сторону)."""
    stmt = select(Message.id).where(
        or_(
            (Message.sender_id == a.id) & (Message.recipient_user_id == b.id),
            (Message.sender_id == b.id) & (Message.recipient_user_id == a.id),
        )
    ).limit(1)
    return db.execute(stmt).first() is not None


def can_view_profile(db: Session, target: User, viewer: User | None) -> bool:
    """Правила видимости профиля."""
    if viewer and viewer.id == target.id:
        return True
    if not target.is_active:
        return False
    match target.visibility:
        case Visibility.PUBLIC:
            return True
        case Visibility.CONTACTS:
            return bool(viewer) and has_contact(db, target, viewer)
        case Visibility.PRIVATE:
            # Профиль не появляется в списках, но доступен по прямой ссылке.
            return True
        case Visibility.INVISIBLE:
            return False
    return False


def is_listable(user: User) -> bool:
    """Попадает ли пользователь в поиск и публичные списки."""
    return user.is_active and user.visibility in (Visibility.PUBLIC, Visibility.CONTACTS)


def public_profile(
    db: Session, user: User | None, viewer: User | None, *, anonymous: bool = False
) -> UserPublic | None:
    """Единая точка, где профиль превращается в безопасный ответ API."""
    if anonymous or user is None:
        return ANONYMOUS_PROFILE
    if not can_view_profile(db, user, viewer):
        return ANONYMOUS_PROFILE.model_copy(update={"handle": "hidden", "display_name": "Скрытый профиль"})
    return UserPublic(
        handle=user.handle,
        display_name=user.display_name_encrypted,
        bio=user.bio_encrypted,
        visibility=user.visibility,
        created_at=user.created_at,
        is_anonymous=False,
    )
