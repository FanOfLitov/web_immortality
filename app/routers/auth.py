"""Регистрация и вход. Аккаунт нужен только для управления своими капсулами."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..crypto import blind_index, create_access_token, hash_password, verify_password
from ..db import get_db
from ..models import User
from ..schemas import LoginRequest, RegisterRequest, TokenResponse, UserOut
from ..services.security import COOKIE_NAME, get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _to_out(user: User) -> UserOut:
    return UserOut(
        handle=user.handle,
        display_name=user.display_name,
        email=user.email_encrypted,
        is_vip=user.is_vip,
        created_at=user.created_at,
    )


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        samesite="lax",
        secure=not settings.debug,
        max_age=settings.access_token_ttl_minutes * 60,
        path="/",
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    email_idx = blind_index(payload.email)

    if db.scalar(select(User).where(User.handle == payload.handle)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Такой логин уже занят")
    if db.scalar(select(User).where(User.email_index == email_idx)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Такой e-mail уже зарегистрирован")

    user = User(
        handle=payload.handle,
        email_index=email_idx,
        email_encrypted=payload.email,
        display_name=payload.display_name or payload.handle,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.token_version)
    _set_cookie(response, token)
    return TokenResponse(access_token=token, user=_to_out(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    login_value = payload.login.strip()
    user = db.scalar(select(User).where(User.handle == login_value.lower()))
    if user is None:
        user = db.scalar(select(User).where(User.email_index == blind_index(login_value)))

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный логин или пароль")

    token = create_access_token(user.id, user.token_version)
    _set_cookie(response, token)
    return TokenResponse(access_token=token, user=_to_out(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> Response:
    response.delete_cookie(COOKIE_NAME, path="/")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return _to_out(user)
