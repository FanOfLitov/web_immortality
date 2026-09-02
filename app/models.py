"""Модели предметной области: капсулы, наблюдатели, пользователи, блог."""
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


class Privacy(str, enum.Enum):
    PUBLIC = "public"      # попадает в публичные витрины
    PRIVATE = "private"    # только по уникальной ссылке


class CapsuleStatus(str, enum.Enum):
    SEALED = "sealed"      # запечатана, ждёт даты
    OPENED = "opened"      # вскрыта планировщиком
    FAILED = "failed"      # не удалось разослать уведомления


class Rank(str, enum.Enum):
    """Ранг капсулы по числу наблюдателей (как в оригинале — 5 ступеней)."""

    DUST = "dust"
    STONE = "stone"
    BRONZE = "bronze"
    SILVER = "silver"
    GOLD = "gold"


RANK_THRESHOLDS: list[tuple[int, Rank]] = [
    (100, Rank.GOLD),
    (50, Rank.SILVER),
    (20, Rank.BRONZE),
    (5, Rank.STONE),
    (0, Rank.DUST),
]


def rank_for(observer_count: int) -> Rank:
    for threshold, rank in RANK_THRESHOLDS:
        if observer_count >= threshold:
            return rank
    return Rank.DUST


class User(Base):
    """Аккаунт. Необязателен: капсулу можно создать анонимно."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    handle: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    email_index: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email_encrypted: Mapped[str] = mapped_column(EncryptedText(512))
    display_name: Mapped[str | None] = mapped_column(EncryptedText(256), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(256))

    is_vip: Mapped[bool] = mapped_column(Boolean, default=False)
    token_version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    capsules: Mapped[list["Capsule"]] = relationship(back_populates="owner")


class Capsule(Base):
    """Цифровая капсула времени."""

    __tablename__ = "capsules"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True, index=True)

    title: Mapped[str] = mapped_column(EncryptedText(1024))
    body: Mapped[str] = mapped_column(EncryptedText(65536))
    owner_name: Mapped[str | None] = mapped_column(EncryptedText(512), nullable=True)

    # Почта создателя для уведомления о вскрытии.
    notify_email_encrypted: Mapped[str | None] = mapped_column(EncryptedText(512), nullable=True)

    image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    category: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)

    privacy: Mapped[Privacy] = mapped_column(Enum(Privacy), default=Privacy.PUBLIC, index=True)
    status: Mapped[CapsuleStatus] = mapped_column(
        Enum(CapsuleStatus), default=CapsuleStatus.SEALED, index=True
    )

    sealed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    open_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    dogecoin_protected: Mapped[bool] = mapped_column(Boolean, default=False)

    views: Mapped[int] = mapped_column(Integer, default=0)
    observer_count: Mapped[int] = mapped_column(Integer, default=0)

    delivery_attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    owner: Mapped["User | None"] = relationship(back_populates="capsules")

    observers: Mapped[list["Observer"]] = relationship(
        back_populates="capsule", cascade="all, delete-orphan"
    )
    comments: Mapped[list["Comment"]] = relationship(
        back_populates="capsule", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_capsules_due", "status", "open_at"),
        Index("ix_capsules_showcase", "privacy", "status", "open_at"),
    )

    @property
    def is_open(self) -> bool:
        return self.status is CapsuleStatus.OPENED

    @property
    def rank(self) -> Rank:
        return rank_for(self.observer_count)


class Observer(Base):
    """Наблюдатель: получает письмо в момент вскрытия капсулы."""

    __tablename__ = "observers"

    id: Mapped[int] = mapped_column(primary_key=True)
    capsule_id: Mapped[int] = mapped_column(
        ForeignKey("capsules.id", ondelete="CASCADE"), index=True
    )
    email_index: Mapped[str] = mapped_column(String(64), index=True)
    email_encrypted: Mapped[str] = mapped_column(EncryptedText(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    capsule: Mapped["Capsule"] = relationship(back_populates="observers")

    __table_args__ = (
        UniqueConstraint("capsule_id", "email_index", name="uq_observer_per_capsule"),
    )


class Comment(Base):
    """Комментарий к вскрытой публичной капсуле."""

    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    capsule_id: Mapped[int] = mapped_column(
        ForeignKey("capsules.id", ondelete="CASCADE"), index=True
    )
    author_name: Mapped[str] = mapped_column(EncryptedText(256))
    body: Mapped[str] = mapped_column(EncryptedText(8192))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    capsule: Mapped["Capsule"] = relationship(back_populates="comments")


class BlogPost(Base):
    """Запись блога."""

    __tablename__ = "blog_posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(300))
    excerpt: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )


class ContactMessage(Base):
    """Сообщение из формы обратной связи."""

    __tablename__ = "contact_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(EncryptedText(256))
    email_encrypted: Mapped[str] = mapped_column(EncryptedText(512))
    subject: Mapped[str] = mapped_column(EncryptedText(512))
    body: Mapped[str] = mapped_column(EncryptedText(8192))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SiteStat(Base):
    """Счётчик для «10 189 капсул» — денормализованная статистика."""

    __tablename__ = "site_stats"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[float] = mapped_column(Float, default=0.0)
