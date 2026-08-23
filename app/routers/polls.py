"""Голосования-предсказания: угадай исход события в будущем."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import Poll, PollOption, PollStatus, User, Visibility, Vote
from ..schemas import PollOut, PollResolve, VoteCreate
from ..services.delivery import resolve_poll
from ..services.recommendations import record_interaction
from ..services.security import get_current_user, get_optional_user
from ..services.serializers import serialize_poll

router = APIRouter(prefix="/api/polls", tags=["polls"])


def _load_poll(db: Session, public_id: str) -> Poll:
    poll = db.scalar(
        select(Poll)
        .options(selectinload(Poll.options), selectinload(Poll.author), selectinload(Poll.post))
        .where(Poll.public_id == public_id)
    )
    if poll is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Голосование не найдено")
    return poll


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


@router.get("", response_model=list[PollOut])
def list_polls(
    poll_status: PollStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, le=100),
    offset: int = 0,
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[PollOut]:
    """Открытые предсказания сообщества (скрытые авторы — только анонимно)."""
    stmt = (
        select(Poll)
        .join(User, User.id == Poll.author_id)
        .options(selectinload(Poll.options), selectinload(Poll.author))
        .where(
            Poll.post_id.is_not(None),  # только уже опубликованные
            User.is_active.is_(True),
            (User.visibility != Visibility.INVISIBLE) | (Poll.is_anonymous.is_(True)),
        )
    )
    if poll_status:
        stmt = stmt.where(Poll.status == poll_status)
    stmt = stmt.order_by(Poll.closes_at.asc()).limit(limit).offset(offset)
    return [serialize_poll(db, poll, viewer) for poll in db.scalars(stmt)]


@router.get("/{public_id}", response_model=PollOut)
def get_poll(
    public_id: str,
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> PollOut:
    return serialize_poll(db, _load_poll(db, public_id), viewer)


@router.post("/{public_id}/vote", response_model=PollOut)
def vote(
    public_id: str,
    payload: VoteCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PollOut:
    poll = _load_poll(db, public_id)
    now = datetime.now(timezone.utc)

    if poll.post_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Голосование ещё не опубликовано")
    if poll.status != PollStatus.OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, "Голосование закрыто")
    if _aware(poll.closes_at) <= now:
        poll.status = PollStatus.LOCKED
        db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "Время голосования истекло")

    option = db.get(PollOption, payload.option_id)
    if option is None or option.poll_id != poll.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Такого варианта ответа нет")

    existing = db.scalar(select(Vote).where(Vote.poll_id == poll.id, Vote.user_id == user.id))
    if existing:
        if existing.option_id == option.id:
            return serialize_poll(db, poll, user)
        # Меняем голос: снимаем старый, ставим новый.
        old_option = db.get(PollOption, existing.option_id)
        if old_option:
            old_option.votes = max(old_option.votes - 1, 0)
        existing.option_id = option.id
        existing.created_at = now
        option.votes += 1
    else:
        is_anonymous = (
            payload.is_anonymous if payload.is_anonymous is not None else user.anonymous_by_default
        )
        db.add(
            Vote(
                poll_id=poll.id,
                option_id=option.id,
                user_id=user.id,
                is_anonymous=is_anonymous,
            )
        )
        option.votes += 1
        poll.total_votes += 1

    db.commit()

    if poll.post:
        record_interaction(db, user, poll.post, "vote", weight=2.0)

    db.refresh(poll)
    return serialize_poll(db, poll, user)


@router.post("/{public_id}/resolve", response_model=PollOut)
def resolve(
    public_id: str,
    payload: PollResolve,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PollOut:
    """Автор фиксирует реальный исход — становится видно, кто угадал."""
    poll = _load_poll(db, public_id)
    if poll.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Исход может подвести только автор")
    if poll.status == PollStatus.RESOLVED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Исход уже зафиксирован")

    option = db.get(PollOption, payload.correct_option_id)
    if option is None or option.poll_id != poll.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Такого варианта ответа нет")

    poll = resolve_poll(db, poll, option.id)
    return serialize_poll(db, poll, user)


@router.get("/{public_id}/my-vote", response_model=dict)
def my_vote(
    public_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    poll = _load_poll(db, public_id)
    vote_row = db.scalar(select(Vote).where(Vote.poll_id == poll.id, Vote.user_id == user.id))
    if vote_row is None:
        return {"voted": False}
    return {
        "voted": True,
        "option_id": vote_row.option_id,
        "is_correct": vote_row.is_correct,
        "is_anonymous": vote_row.is_anonymous,
    }
