"""Регистрация, вход, выход, управление профилем и приватностью."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..crypto import blind_index, create_access_token, hash_password, verify_password
from ..db import get_db
from ..models import User
from ..schemas import (
    PasswordChange,
    PrivacyUpdate,
    ProfileUpdate,
    TokenResponse,
    UserLogin,
    UserPrivate,
    UserPublic,
    UserRegister,
)
from ..services.security import get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _private_view(user: User) -> UserPrivate:
    return UserPrivate(
        id=user.id,
        handle=user.handle,
        display_name=user.display_name_encrypted,
        bio=user.bio_encrypted,
        email=user.email_encrypted,
        visibility=user.visibility,
        anonymous_by_default=user.anonymous_by_default,
        searchable_by_email=user.searchable_by_email,
        allow_messages_from_strangers=user.allow_messages_from_strangers,
        created_at=user.created_at,
    )


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        "access_token",
        token,
        httponly=True,          # недоступна из JS — защита от XSS-кражи токена
        samesite="lax",         # защита от CSRF
        secure=not settings.debug,
        max_age=settings.access_token_ttl_minutes * 60,
        path="/",
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    if db.scalar(select(User).where(User.handle == payload.handle)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Такой handle уже занят")

    email_idx = blind_index(payload.email)
    if db.scalar(select(User).where(User.email_index == email_idx)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Этот e-mail уже зарегистрирован")

    user = User(
        handle=payload.handle,
        email_index=email_idx,
        email_encrypted=str(payload.email),
        display_name_encrypted=payload.display_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token, expires_at = create_access_token(user.id, user.token_version)
    _set_auth_cookie(response, token)
    return TokenResponse(access_token=token, expires_at=expires_at, user=_private_view(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    login_value = payload.login.strip().lstrip("@")
    user = db.scalar(select(User).where(User.handle == login_value.lower()))
    if user is None:
        user = db.scalar(select(User).where(User.email_index == blind_index(login_value)))

    # Одинаковый ответ на «нет пользователя» и «неверный пароль».
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный логин или пароль")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Аккаунт деактивирован")

    token, expires_at = create_access_token(user.id, user.token_version)
    _set_auth_cookie(response, token)
    return TokenResponse(access_token=token, expires_at=expires_at, user=_private_view(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> Response:
    response.delete_cookie("access_token", path="/")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserPrivate)
def me(user: User = Depends(get_current_user)) -> UserPrivate:
    return _private_view(user)


@router.patch("/me", response_model=UserPrivate)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPrivate:
    if payload.display_name is not None:
        user.display_name_encrypted = payload.display_name
    if payload.bio is not None:
        user.bio_encrypted = payload.bio or None
    db.commit()
    db.refresh(user)
    return _private_view(user)


@router.patch("/me/privacy", response_model=UserPrivate)
def update_privacy(
    payload: PrivacyUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPrivate:
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return _private_view(user)


@router.post("/me/password", response_model=TokenResponse)
def change_password(
    payload: PasswordChange,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TokenResponse:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Текущий пароль неверен")
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1  # отзываем все старые сессии
    db.commit()
    db.refresh(user)

    token, expires_at = create_access_token(user.id, user.token_version)
    _set_auth_cookie(response, token)
    return TokenResponse(access_token=token, expires_at=expires_at, user=_private_view(user))


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def deactivate(
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    user.is_active = False
    user.token_version += 1
    db.commit()
    response.delete_cookie("access_token", path="/")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me/export", response_model=UserPublic)
def export_hint(user: User = Depends(get_current_user)) -> UserPublic:
    """Заглушка-указатель: полный экспорт данных — в /api/messages/sent."""
    return UserPublic(
        handle=user.handle,
        display_name=user.display_name_encrypted,
        bio=user.bio_encrypted,
        visibility=user.visibility,
        created_at=user.created_at,
    )
