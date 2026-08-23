"""Отложенные сообщения: личные, на почту и на стену."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from ..crypto import blind_index, random_token
from ..db import get_db
from ..models import (
    DeliveryStatus,
    Message,
    MessageKind,
    Poll,
    PollOption,
    User,
)
from ..schemas import MessageCreate, MessageOut, PollDraft
from ..services.security import get_current_user
from ..services.serializers import serialize_message

router = APIRouter(prefix="/api/messages", tags=["messages"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def attach_poll(
    db: Session, draft: PollDraft, *, author: User, message: Message | None, is_anonymous: bool,
    topic: str | None, default_closes_at: datetime,
) -> Poll:
    poll = Poll(
        public_id=random_token(9),
        author_id=author.id,
        message_id=message.id if message else None,
        question_encrypted=draft.question.strip(),
        topic=topic,
        is_anonymous=is_anonymous,
        closes_at=draft.closes_at or default_closes_at,
        resolves_at=draft.resolves_at,
    )
    db.add(poll)
    db.flush()
    for position, text in enumerate(draft.options):
        db.add(PollOption(poll_id=poll.id, position=position, text_encrypted=text))
    db.flush()
    return poll


@router.post("", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
def create_message(
    payload: MessageCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageOut:
    """Создаёт капсулу времени. Доставку выполнит планировщик в deliver_at."""
    recipient: User | None = None
    recipient_email_index: str | None = None
    recipient_email: str | None = None

    if payload.kind == MessageKind.DIRECT:
        recipient = db.scalar(select(User).where(User.handle == payload.recipient_handle))
        if recipient is None or not recipient.is_active:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Получатель не найден")
        if recipient.id != user.id and not recipient.allow_messages_from_strangers:
            from ..services.security import has_contact

            if not has_contact(db, recipient, user):
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN,
                    "Пользователь принимает сообщения только от контактов",
                )

    elif payload.kind == MessageKind.EMAIL:
        recipient_email = str(payload.recipient_email)
        recipient_email_index = blind_index(recipient_email)

    is_anonymous = (
        payload.is_anonymous if payload.is_anonymous is not None else user.anonymous_by_default
    )

    message = Message(
        public_id=random_token(9),
        sender_id=user.id,
        kind=payload.kind,
        recipient_user_id=recipient.id if recipient else None,
        recipient_email_index=recipient_email_index,
        recipient_email_encrypted=recipient_email,
        subject_encrypted=payload.subject,
        body_encrypted=payload.body,
        topic=(payload.topic or "").strip().lower() or None,
        is_anonymous=is_anonymous,
        deliver_at=payload.deliver_at,
        status=DeliveryStatus.SCHEDULED,
    )
    db.add(message)
    db.flush()

    if payload.poll:
        attach_poll(
            db, payload.poll, author=user, message=message, is_anonymous=is_anonymous,
            topic=message.topic, default_closes_at=payload.deliver_at,
        )

    db.commit()
    db.refresh(message)
    return serialize_message(db, message, user)


@router.get("/sent", response_model=list[MessageOut])
def list_sent(
    status_filter: DeliveryStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MessageOut]:
    stmt = (
        select(Message)
        .options(selectinload(Message.poll).selectinload(Poll.options))
        .where(Message.sender_id == user.id)
    )
    if status_filter:
        stmt = stmt.where(Message.status == status_filter)
    stmt = stmt.order_by(Message.deliver_at.asc()).limit(limit).offset(offset)
    return [serialize_message(db, m, user) for m in db.scalars(stmt)]


@router.get("/inbox", response_model=list[MessageOut])
def list_inbox(
    include_pending: bool = Query(default=False, description="Показывать ещё не раскрытые капсулы"),
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MessageOut]:
    """Входящие. По умолчанию — только доставленные (раскрытые) капсулы."""
    stmt = (
        select(Message)
        .options(selectinload(Message.poll).selectinload(Poll.options))
        .where(Message.recipient_user_id == user.id, Message.kind == MessageKind.DIRECT)
    )
    if include_pending:
        stmt = stmt.where(
            Message.status.in_([DeliveryStatus.DELIVERED, DeliveryStatus.SCHEDULED])
        )
    else:
        stmt = stmt.where(Message.status == DeliveryStatus.DELIVERED)
    stmt = stmt.order_by(Message.deliver_at.desc()).limit(limit).offset(offset)
    return [serialize_message(db, m, user) for m in db.scalars(stmt)]


@router.get("/{public_id}", response_model=MessageOut)
def get_message(
    public_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageOut:
    message = db.scalar(
        select(Message)
        .options(selectinload(Message.poll).selectinload(Poll.options))
        .where(Message.public_id == public_id)
    )
    if message is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Сообщение не найдено")
    if user.id not in (message.sender_id, message.recipient_user_id or -1):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа к этому сообщению")

    # Отмечаем прочтение — только получателем и только раскрытую капсулу.
    if (
        message.recipient_user_id == user.id
        and message.status == DeliveryStatus.DELIVERED
        and message.read_at is None
    ):
        message.read_at = _now()
        db.commit()
        db.refresh(message)

    return serialize_message(db, message, user)


@router.delete("/{public_id}", response_model=MessageOut)
def cancel_message(
    public_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageOut:
    """Отменяет ещё не доставленную капсулу."""
    message = db.scalar(select(Message).where(Message.public_id == public_id))
    if message is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Сообщение не найдено")
    if message.sender_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Отменить может только отправитель")
    if message.status != DeliveryStatus.SCHEDULED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Капсула уже доставлена или отменена")

    message.status = DeliveryStatus.CANCELLED
    db.commit()
    db.refresh(message)
    return serialize_message(db, message, user)


@router.get("/threads/{handle}", response_model=list[MessageOut])
def thread_with(
    handle: str,
    limit: int = Query(default=100, le=300),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MessageOut]:
    """Переписка с конкретным пользователем (обе стороны)."""
    other = db.scalar(select(User).where(User.handle == handle.strip().lstrip("@").lower()))
    if other is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")

    stmt = (
        select(Message)
        .options(selectinload(Message.poll).selectinload(Poll.options))
        .where(
            Message.kind == MessageKind.DIRECT,
            or_(
                (Message.sender_id == user.id) & (Message.recipient_user_id == other.id),
                (Message.sender_id == other.id) & (Message.recipient_user_id == user.id),
            ),
            # Чужие капсулы видны только после доставки.
            or_(
                Message.sender_id == user.id,
                Message.status == DeliveryStatus.DELIVERED,
            ),
        )
        .order_by(Message.deliver_at.asc())
        .limit(limit)
    )
    return [serialize_message(db, m, user) for m in db.scalars(stmt)]
