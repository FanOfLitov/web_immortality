"""Pydantic-схемы запросов и ответов."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .config import settings
from .models import CapsuleStatus, Privacy, Rank

HANDLE_RE = re.compile(r"^[a-z0-9_]{3,40}$")

CATEGORIES = [
    "predictions",
    "personal",
    "family",
    "sports",
    "technology",
    "economy",
    "society",
    "other",
]


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def validate_open_at(value: datetime) -> datetime:
    value = _aware(value)
    now = datetime.now(timezone.utc)
    if value <= now + timedelta(seconds=settings.min_future_seconds - 5):
        raise ValueError("Дата вскрытия должна быть минимум на минуту в будущем")
    if value > now + timedelta(days=settings.max_future_days):
        raise ValueError("Максимальный срок — 100 лет")
    return value


# --- Аутентификация ---------------------------------------------------------

class RegisterRequest(BaseModel):
    handle: str
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=120)

    @field_validator("handle")
    @classmethod
    def _handle(cls, v: str) -> str:
        v = v.strip().lower()
        if not HANDLE_RE.match(v):
            raise ValueError("Логин: 3-40 символов, латиница, цифры, подчёркивание")
        return v


class LoginRequest(BaseModel):
    login: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    handle: str
    display_name: str | None = None
    email: str | None = None
    is_vip: bool = False
    created_at: datetime | None = None


# --- Капсулы ----------------------------------------------------------------

class CapsuleCreate(BaseModel):
    title: str = Field(min_length=1, max_length=settings.max_title_length)
    body: str = Field(min_length=1, max_length=settings.max_body_length)
    open_at: datetime
    privacy: Privacy = Privacy.PUBLIC
    owner_name: str | None = Field(default=None, max_length=120)
    notify_email: EmailStr | None = None
    category: str | None = None
    image_path: str | None = Field(default=None, max_length=255)
    dogecoin_protected: bool = False

    @field_validator("open_at")
    @classmethod
    def _open_at(cls, v: datetime) -> datetime:
        return validate_open_at(v)

    @field_validator("category")
    @classmethod
    def _category(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().lower()
        if v not in CATEGORIES:
            raise ValueError(f"Категория должна быть одной из: {', '.join(CATEGORIES)}")
        return v

    @field_validator("title", "body")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Поле не может быть пустым")
        return v.strip()


class CapsuleOut(BaseModel):
    slug: str
    title: str
    body: str | None = None          # None, пока капсула запечатана
    is_sealed: bool
    status: CapsuleStatus
    privacy: Privacy
    owner_name: str | None = None
    owner_handle: str | None = None
    category: str | None = None
    image_url: str | None = None
    sealed_at: datetime
    open_at: datetime
    opened_at: datetime | None = None
    seconds_remaining: int
    views: int
    observer_count: int
    rank: Rank
    is_featured: bool
    dogecoin_protected: bool
    can_manage: bool = False
    comment_count: int = 0


class CapsuleListOut(BaseModel):
    items: list[CapsuleOut]
    total: int
    limit: int
    offset: int


class CapsuleCreated(BaseModel):
    slug: str
    url: str
    open_at: datetime
    manage_token: str | None = None


class ObserverCreate(BaseModel):
    email: EmailStr


class ObserverResult(BaseModel):
    observing: bool
    observer_count: int
    rank: Rank


class CommentCreate(BaseModel):
    author_name: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=4000)

    @field_validator("author_name", "body")
    @classmethod
    def _strip(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Поле не может быть пустым")
        return v.strip()


class CommentOut(BaseModel):
    id: int
    author_name: str
    body: str
    created_at: datetime


# --- Витрины и статистика ---------------------------------------------------

class TimelineDay(BaseModel):
    date: str
    count: int


class StatsOut(BaseModel):
    total: int
    sealed: int
    opened: int
    observers: int


class HomeOut(BaseModel):
    stats: StatsOut
    timeline: list[TimelineDay]
    recent: list[CapsuleOut]
    featured: list[CapsuleOut]


# --- Блог и контакты --------------------------------------------------------

class BlogPostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    title: str
    excerpt: str
    body: str | None = None
    image_path: str | None = None
    published_at: datetime


class ContactCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)
    captcha_id: str
    captcha_answer: int


class CaptchaOut(BaseModel):
    captcha_id: str
    question: str


TokenResponse.model_rebuild()
