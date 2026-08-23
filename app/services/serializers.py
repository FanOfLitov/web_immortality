"""Преобразование моделей в схемы ответа с учётом приватности и «печати»."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import DeliveryStatus, Message, Poll, PollStatus, Post, User, Vote
from ..schemas import MessageOut, PollOptionOut, PollOut, PostOut
from .security import public_profile


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def serialize_poll(db: Session, poll: Poll | None, viewer: User | None) -> PollOut | None:
    if poll is None:
        return None

    my_vote: Vote | None = None
    if viewer is not None:
        my_vote = db.scalar(
            select(Vote).where(Vote.poll_id == poll.id, Vote.user_id == viewer.id)
        )

    total = poll.total_votes or 0
    options = [
        PollOptionOut(
            id=option.id,
            text=option.text_encrypted,
            votes=option.votes,
            share=round(option.votes / total, 4) if total else 0.0,
            is_correct=(
                option.id == poll.correct_option_id
                if poll.status == PollStatus.RESOLVED
                else None
            ),
        )
        for option in poll.options
    ]

    return PollOut(
        public_id=poll.public_id,
        question=poll.question_encrypted,
        topic=poll.topic,
        status=poll.status,
        author=public_profile(db, poll.author, viewer, anonymous=poll.is_anonymous),
        options=options,
        total_votes=total,
        closes_at=_aware(poll.closes_at),
        resolves_at=_aware(poll.resolves_at) if poll.resolves_at else None,
        created_at=_aware(poll.created_at),
        my_vote_option_id=my_vote.option_id if my_vote else None,
        my_vote_is_correct=my_vote.is_correct if my_vote else None,
    )


def serialize_post(db: Session, post: Post, viewer: User | None) -> PostOut:
    return PostOut(
        public_id=post.public_id,
        body=post.body_encrypted,
        topic=post.topic,
        author=public_profile(db, post.author, viewer, anonymous=post.is_anonymous),
        is_anonymous=post.is_anonymous,
        written_at=_aware(post.written_at),
        published_at=_aware(post.published_at),
        time_gap_days=round(post.time_gap_days, 2),
        views=post.views,
        likes=post.likes,
        poll=serialize_poll(db, post.poll, viewer),
    )


def serialize_message(
    db: Session, message: Message, viewer: User | None, *, force_reveal: bool = False
) -> MessageOut:
    """Тело письма скрыто, пока капсула не доставлена.

    Исключение — автор: он всегда видит, что сам написал (force_reveal).
    """
    is_sender = viewer is not None and viewer.id == message.sender_id
    delivered = message.status == DeliveryStatus.DELIVERED
    reveal = delivered or force_reveal or is_sender
    sealed = not reveal

    # Получателю не показываем даже отправителя, если тот скрыт анонимностью.
    sender_view = public_profile(db, message.sender, viewer, anonymous=message.is_anonymous and not is_sender)

    return MessageOut(
        public_id=message.public_id,
        kind=message.kind,
        status=message.status,
        topic=message.topic,
        subject=message.subject_encrypted if reveal else None,
        body=message.body_encrypted if reveal else None,
        sender=sender_view,
        recipient_handle=message.recipient.handle if message.recipient else None,
        recipient_email=message.recipient_email_encrypted if is_sender else None,
        is_anonymous=message.is_anonymous,
        created_at=_aware(message.created_at),
        deliver_at=_aware(message.deliver_at),
        delivered_at=_aware(message.delivered_at) if message.delivered_at else None,
        read_at=_aware(message.read_at) if message.read_at else None,
        is_sealed=sealed,
        poll=serialize_poll(db, message.poll, viewer),
    )
