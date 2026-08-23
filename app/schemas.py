"""Pydantic-схемы: валидация входа и форма ответов API."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from .config import settings
from .models import DeliveryStatus, MessageKind, PollStatus, Visibility

HANDLE_RE = re.compile(r"^[a-z0-9_]{3,32}$")


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _validate_future(value: datetime) -> datetime:
    value = _aware(value)
    now = datetime.now(timezone.utc)
    if value <= now + timedelta(seconds=1):
        raise ValueError("Дата доставки должна быть в будущем")
    if value > now + timedelta(days=settings.max_future_days):
        raise ValueError(f"Максимальный горизонт — {settings.max_future_days} дней")
    return value


# ── Пользователи и аутентификация ───────────────────────────────────────────
class UserRegister(BaseModel):
    handle: str = Field(min_length=3, max_length=32)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=64)

    @field_validator("handle")
    @classmethod
    def check_handle(cls, v: str) -> str:
        v = v.strip().lower()
        if not HANDLE_RE.match(v):
            raise ValueError("Handle: 3-32 символа, только a-z, 0-9 и _")
        return v


class UserLogin(BaseModel):
    login: str = Field(description="handle или e-mail")
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: "UserPublic"


class PrivacyUpdate(BaseModel):
    visibility: Visibility | None = None
    anonymous_by_default: bool | None = None
    searchable_by_email: bool | None = None
    allow_messages_from_strangers: bool | None = None


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=64)
    bio: str | None = Field(default=None, max_length=500)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UserPublic(BaseModel):
    """Профиль в том виде, в каком его позволено показать смотрящему."""

    model_config = ConfigDict(from_attributes=True)

    handle: str
    display_name: str
    bio: str | None = None
    visibility: Visibility
    created_at: datetime | None = None
    is_anonymous: bool = False


class UserPrivate(UserPublic):
    id: int
    email: EmailStr
    anonymous_by_default: bool
    searchable_by_email: bool
    allow_messages_from_strangers: bool


# ── Сообщения ───────────────────────────────────────────────────────────────
class PollDraft(BaseModel):
    """Голосование, прикреплённое к капсуле."""

    question: str = Field(min_length=3, max_length=300)
    options: list[str] = Field(min_length=2, max_length=8)
    closes_at: datetime | None = None
    resolves_at: datetime | None = None

    @field_validator("options")
    @classmethod
    def check_options(cls, v: list[str]) -> list[str]:
        cleaned = [o.strip() for o in v if o and o.strip()]
        if len(cleaned) < 2:
            raise ValueError("Нужно минимум 2 непустых варианта ответа")
        if len(set(map(str.lower, cleaned))) != len(cleaned):
            raise ValueError("Варианты ответа не должны повторяться")
        return cleaned


class MessageCreate(BaseModel):
    kind: MessageKind
    body: str = Field(min_length=1, max_length=settings.max_body_length)
    deliver_at: datetime
    subject: str | None = Field(default=None, max_length=200)
    topic: str | None = Field(default=None, max_length=40)
    recipient_handle: str | None = None
    recipient_email: EmailStr | None = None
    is_anonymous: bool | None = None
    poll: PollDraft | None = None

    @field_validator("deliver_at")
    @classmethod
    def check_deliver_at(cls, v: datetime) -> datetime:
        return _validate_future(v)

    @model_validator(mode="after")
    def check_recipient(self) -> "MessageCreate":
        if self.kind == MessageKind.DIRECT and not self.recipient_handle:
            raise ValueError("Для личного сообщения укажите recipient_handle")
        if self.kind == MessageKind.EMAIL and not self.recipient_email:
            raise ValueError("Для письма укажите recipient_email")
        if self.recipient_handle:
            self.recipient_handle = self.recipient_handle.strip().lstrip("@").lower()
        if self.poll:
            deliver = _aware(self.deliver_at)
            closes = _aware(self.poll.closes_at) if self.poll.closes_at else deliver
            if closes < datetime.now(timezone.utc):
                raise ValueError("Голосование не может закрываться в прошлом")
            self.poll.closes_at = closes
            if self.poll.resolves_at:
                resolves = _aware(self.poll.resolves_at)
                if resolves < closes:
                    raise ValueError("Разрешение исхода должно быть не раньше закрытия голосования")
                self.poll.resolves_at = resolves
        return self


class MessageOut(BaseModel):
    public_id: str
    kind: MessageKind
    status: DeliveryStatus
    topic: str | None
    subject: str | None
    # Тело скрыто до момента доставки — «капсула запечатана».
    body: str | None
    sender: UserPublic | None
    recipient_handle: str | None
    recipient_email: str | None
    is_anonymous: bool
    created_at: datetime
    deliver_at: datetime
    delivered_at: datetime | None
    read_at: datetime | None
    is_sealed: bool
    poll: "PollOut | None" = None


# ── Голосования ─────────────────────────────────────────────────────────────
class PollOptionOut(BaseModel):
    id: int
    text: str
    votes: int
    share: float
    is_correct: bool | None = None


class PollOut(BaseModel):
    public_id: str
    question: str
    topic: str | None
    status: PollStatus
    author: UserPublic | None
    options: list[PollOptionOut]
    total_votes: int
    closes_at: datetime
    resolves_at: datetime | None
    created_at: datetime
    my_vote_option_id: int | None = None
    my_vote_is_correct: bool | None = None


class VoteCreate(BaseModel):
    option_id: int
    is_anonymous: bool | None = None


class PollResolve(BaseModel):
    correct_option_id: int


# ── Посты и лента ───────────────────────────────────────────────────────────
class PostOut(BaseModel):
    public_id: str
    body: str
    topic: str | None
    author: UserPublic | None
    is_anonymous: bool
    written_at: datetime
    published_at: datetime
    time_gap_days: float
    views: int
    likes: int
    poll: PollOut | None = None


class FeedItem(BaseModel):
    post: PostOut
    score: float
    reasons: list[str]


class FeedResponse(BaseModel):
    items: list[FeedItem]
    total: int


class WallPostCreate(BaseModel):
    """Публикация сразу, без ожидания (для быстрой записи на стену)."""

    body: str = Field(min_length=1, max_length=settings.max_body_length)
    topic: str | None = Field(default=None, max_length=40)
    is_anonymous: bool | None = None
    poll: PollDraft | None = None


TokenResponse.model_rebuild()
MessageOut.model_rebuild()
