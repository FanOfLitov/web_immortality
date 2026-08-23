"""Доставка капсул времени: превращение созревших сообщений в события.

Логика вынесена из планировщика, чтобы её можно было вызвать вручную
(в тестах и через POST /api/admin/run-scheduler) и получить детерминированный
результат.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..crypto import random_token
from ..models import (
    DeliveryStatus,
    Message,
    MessageKind,
    Poll,
    PollStatus,
    Post,
    Vote,
)
from .mailer import MailError, render_capsule_email, send_email

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def deliver_message(db: Session, message: Message) -> bool:
    """Доставляет одну капсулу. True — успех, False — временная ошибка."""
    now = _now()
    try:
        if message.kind == MessageKind.EMAIL:
            recipient = message.recipient_email_encrypted
            if not recipient:
                raise MailError("Не указан адрес получателя")
            sender_label = (
                "Аноним"
                if message.is_anonymous
                else f"{message.sender.display_name_encrypted} (@{message.sender.handle})"
            )
            subject = message.subject_encrypted or "Капсула времени из прошлого"
            body = render_capsule_email(sender_label, _aware(message.created_at) or now, message.body_encrypted)
            transport = send_email(recipient, subject, body)
            logger.info("Капсула %s отправлена на почту (%s)", message.public_id, transport)

        elif message.kind == MessageKind.WALL:
            _publish_post(db, message)

        # DIRECT: ничего слать не нужно — сообщение просто становится видимым
        # во входящих у получателя (статус delivered снимает «печать»).

        message.status = DeliveryStatus.DELIVERED
        message.delivered_at = now
        message.last_error = None
        return True

    except MailError as exc:
        message.attempts += 1
        message.last_error = str(exc)
        if message.attempts >= settings.max_delivery_attempts:
            message.status = DeliveryStatus.FAILED
            logger.error("Капсула %s окончательно не доставлена: %s", message.public_id, exc)
        else:
            logger.warning(
                "Капсула %s: попытка %s/%s не удалась (%s)",
                message.public_id, message.attempts, settings.max_delivery_attempts, exc,
            )
        return False

    except Exception as exc:  # noqa: BLE001 — любая ошибка не должна ронять цикл
        message.attempts += 1
        message.last_error = f"{type(exc).__name__}: {exc}"
        if message.attempts >= settings.max_delivery_attempts:
            message.status = DeliveryStatus.FAILED
        logger.exception("Ошибка доставки капсулы %s", message.public_id)
        return False


def _publish_post(db: Session, message: Message) -> Post:
    """Публикует капсулу на стене — так рождается пост из прошлого."""
    existing = db.scalar(select(Post).where(Post.message_id == message.id))
    if existing:
        return existing

    post = Post(
        public_id=random_token(9),
        message_id=message.id,
        author_id=message.sender_id,
        body_encrypted=message.body_encrypted,
        topic=message.topic,
        is_anonymous=message.is_anonymous,
        written_at=_aware(message.created_at) or _now(),
        published_at=_now(),
    )
    db.add(post)
    db.flush()

    # Голосование, приложенное к капсуле, «переезжает» на опубликованный пост.
    if message.poll:
        message.poll.post_id = post.id
        db.flush()
    return post


def process_due_messages(db: Session, *, limit: int | None = None) -> dict[str, int]:
    """Обрабатывает все созревшие капсулы. Возвращает статистику."""
    limit = limit or settings.scheduler_batch_size
    now = _now()
    stmt = (
        select(Message)
        .options(selectinload(Message.sender), selectinload(Message.poll))
        .where(Message.status == DeliveryStatus.SCHEDULED, Message.deliver_at <= now)
        .order_by(Message.deliver_at)
        .limit(limit)
    )
    due = list(db.scalars(stmt))

    stats = {"processed": 0, "delivered": 0, "failed": 0}
    for message in due:
        stats["processed"] += 1
        if deliver_message(db, message):
            stats["delivered"] += 1
        else:
            stats["failed"] += 1
    if due:
        db.commit()
    return stats


def close_due_polls(db: Session) -> int:
    """Закрывает голосования, у которых вышел срок приёма голосов."""
    now = _now()
    polls = list(
        db.scalars(
            select(Poll).where(Poll.status == PollStatus.OPEN, Poll.closes_at <= now)
        )
    )
    for poll in polls:
        poll.status = PollStatus.LOCKED
    if polls:
        db.commit()
    return len(polls)


def resolve_poll(db: Session, poll: Poll, correct_option_id: int) -> Poll:
    """Фиксирует исход: помечает верные голоса — угадавшие получают правоту."""
    poll.correct_option_id = correct_option_id
    poll.status = PollStatus.RESOLVED
    poll.resolves_at = poll.resolves_at or _now()
    for vote in db.scalars(select(Vote).where(Vote.poll_id == poll.id)):
        vote.is_correct = vote.option_id == correct_option_id
    db.commit()
    db.refresh(poll)
    return poll


def run_maintenance(db: Session) -> dict[str, int]:
    """Один тик планировщика."""
    stats = process_due_messages(db)
    stats["polls_closed"] = close_due_polls(db)
    return stats
