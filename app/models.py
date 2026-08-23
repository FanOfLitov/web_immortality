"""Модели предметной области.

Ключевые сущности:
    User          — профиль с шифрованными полями и настройками приватности.
    Message       — отложенное сообщение (в личку, на e-mail или на стену).
    Post          — публикация на стене (появляется, когда капсула «созрела»).
    Poll/Option   — голосование-предсказание с вариантами ответа.
    Vote          — голос пользователя.
    Interaction   — просмотры/лайки, топливо для ленты рекомендаций.
"""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .crypto import EncryptedText
from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Visibility(str, enum.Enum):
    """Кто видит профиль пользователя."""

    PUBLIC = "public"        # виден всем
    CONTACTS = "contacts"    # только тем, с кем есть переписка
    PRIVATE = "private"      # виден только по прямой ссылке/handle
    INVISIBLE = "invisible"  # полностью скрыт: нет в поиске, нет в списках


class MessageKind(str, enum.Enum):
    DIRECT = "direct"  # конкретному пользователю
    EMAIL = "email"    # на почту (в т.ч. незарегистрированному адресату)
    WALL = "wall"      # публикация на стене


class DeliveryStatus(str, enum.Enum):
    SCHEDULED = "scheduled"
    DELIVERED = "delivered"
    FAILED = "failed"
    CANCELLED = "cancelled"


class PollStatus(str, enum.Enum):
    OPEN = "open"          # приём голосов
    LOCKED = "locked"      # голосование закрыто, исход неизвестен
    RESOLVED = "resolved"  # известен правильный ответ


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    handle: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    email_index: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email_encrypted: Mapped[str] = mapped_column(EncryptedText)
    display_name_encrypted: Mapped[str] = mapped_column(EncryptedText)
    bio_encrypted: Mapped[str | None] = mapped_column(EncryptedText, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))

    # Приватность
    visibility: Mapped[Visibility] = mapped_column(Enum(Visibility), default=Visibility.PUBLIC)
    anonymous_by_default: Mapped[bool] = mapped_column(Boolean, default=False)
    searchable_by_email: Mapped[bool] = mapped_column(Boolean, default=True)
    allow_messages_from_strangers: Mapped[bool] = mapped_column(Boolean, default=True)

    token_version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sent_messages: Mapped[list["Message"]] = relationship(
        back_populates="sender", foreign_keys="Message.sender_id", cascade="all, delete-orphan"
    )
    posts: Mapped[list["Post"]] = relationship(back_populates="author", cascade="all, delete-orphan")

    @property
    def is_hidden(self) -> bool:
        return self.visibility in (Visibility.PRIVATE, Visibility.INVISIBLE)


class Message(Base):
    """Капсула времени: создаётся сейчас, доставляется в будущем."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[MessageKind] = mapped_column(Enum(MessageKind), index=True)

    recipient_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    recipient_email_index: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    recipient_email_encrypted: Mapped[str | None] = mapped_column(EncryptedText, nullable=True)

    subject_encrypted: Mapped[str | None] = mapped_column(EncryptedText, nullable=True)
    body_encrypted: Mapped[str] = mapped_column(EncryptedText)
    topic: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)

    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    deliver_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    status: Mapped[DeliveryStatus] = mapped_column(
        Enum(DeliveryStatus), default=DeliveryStatus.SCHEDULED, index=True
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    sender: Mapped["User"] = relationship(back_populates="sent_messages", foreign_keys=[sender_id])
    recipient: Mapped["User | None"] = relationship(foreign_keys=[recipient_user_id])
    post: Mapped["Post | None"] = relationship(back_populates="message", uselist=False)
    poll: Mapped["Poll | None"] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_messages_due", "status", "deliver_at"),
        Index("ix_messages_inbox", "recipient_user_id", "status", "deliver_at"),
    )


class Post(Base):
    """Опубликованная на стене капсула — то, из чего собирается лента."""

    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    message_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    body_encrypted: Mapped[str] = mapped_column(EncryptedText)
    topic: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False)

    # written_at — когда автор написал текст (в прошлом),
    # published_at — когда капсула раскрылась.
    written_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    views: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    hot_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)

    author: Mapped["User"] = relationship(back_populates="posts")
    message: Mapped["Message | None"] = relationship(back_populates="post")
    poll: Mapped["Poll | None"] = relationship(back_populates="post", uselist=False)

    @property
    def time_gap_days(self) -> float:
        """Сколько лет/дней текст пролежал в капсуле."""
        return max((self.published_at - self.written_at).total_seconds() / 86400.0, 0.0)


class Poll(Base):
    """Голосование-предсказание: «угадай исход в будущем»."""

    __tablename__ = "polls"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), nullable=True, unique=True
    )
    post_id: Mapped[int | None] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), nullable=True, unique=True
    )

    question_encrypted: Mapped[str] = mapped_column(EncryptedText)
    topic: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    resolves_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[PollStatus] = mapped_column(Enum(PollStatus), default=PollStatus.OPEN, index=True)

    # use_alter — разрывает цикл polls <-> poll_options при создании таблиц.
    correct_option_id: Mapped[int | None] = mapped_column(
        ForeignKey("poll_options.id", ondelete="SET NULL", use_alter=True,
                   name="fk_polls_correct_option"),
        nullable=True,
    )
    total_votes: Mapped[int] = mapped_column(Integer, default=0)

    options: Mapped[list["PollOption"]] = relationship(
        back_populates="poll",
        cascade="all, delete-orphan",
        foreign_keys="PollOption.poll_id",
        order_by="PollOption.position",
    )
    votes: Mapped[list["Vote"]] = relationship(back_populates="poll", cascade="all, delete-orphan")
    message: Mapped["Message | None"] = relationship(back_populates="poll")
    post: Mapped["Post | None"] = relationship(back_populates="poll")
    author: Mapped["User"] = relationship()


class PollOption(Base):
    __tablename__ = "poll_options"

    id: Mapped[int] = mapped_column(primary_key=True)
    poll_id: Mapped[int] = mapped_column(ForeignKey("polls.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    text_encrypted: Mapped[str] = mapped_column(EncryptedText)
    votes: Mapped[int] = mapped_column(Integer, default=0)

    poll: Mapped["Poll"] = relationship(back_populates="options", foreign_keys=[poll_id])


class Vote(Base):
    __tablename__ = "votes"

    id: Mapped[int] = mapped_column(primary_key=True)
    poll_id: Mapped[int] = mapped_column(ForeignKey("polls.id", ondelete="CASCADE"), index=True)
    option_id: Mapped[int] = mapped_column(ForeignKey("poll_options.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    poll: Mapped["Poll"] = relationship(back_populates="votes")
    option: Mapped["PollOption"] = relationship()

    __table_args__ = (UniqueConstraint("poll_id", "user_id", name="uq_vote_per_user"),)


class Interaction(Base):
    """Сигналы для рекомендаций: просмотры, лайки, голоса."""

    __tablename__ = "interactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # view | like | vote
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    topic: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    __table_args__ = (Index("ix_interactions_user_post", "user_id", "post_id", "kind"),)
