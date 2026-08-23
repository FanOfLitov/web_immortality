"""Лента рекомендаций.

Скор поста = взвешенная сумма сигналов:
    свежесть публикации   — экспоненциальное затухание;
    вовлечённость         — лайки/просмотры с логарифмическим сглаживанием;
    «эффект капсулы»      — чем дольше текст пролежал, тем интереснее;
    интерес к теме        — из истории взаимодействий пользователя;
    активность голосования — открытые предсказания поднимаются выше;
    штраф за уже увиденное и за собственные посты.

Всё считается на стороне БД + Python без внешних зависимостей, поэтому лента
работает и на пустой базе (тогда это просто хронология).
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..models import Interaction, Poll, PollStatus, Post, User, Visibility

W_FRESHNESS = 1.0
W_ENGAGEMENT = 0.8
W_CAPSULE = 0.9
W_TOPIC = 1.2
W_POLL = 0.7
P_SEEN = -1.5
P_OWN = -0.6

FRESHNESS_HALF_LIFE_HOURS = 36.0
TOPIC_HISTORY_DAYS = 60


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def topic_affinity(db: Session, user: User | None) -> dict[str, float]:
    """Нормированный интерес пользователя к темам."""
    if user is None:
        return {}
    since = _now() - timedelta(days=TOPIC_HISTORY_DAYS)
    rows = db.execute(
        select(Interaction.topic, func.sum(Interaction.weight))
        .where(
            Interaction.user_id == user.id,
            Interaction.topic.is_not(None),
            Interaction.created_at >= since,
        )
        .group_by(Interaction.topic)
    ).all()
    if not rows:
        return {}
    total = sum(float(weight or 0) for _, weight in rows) or 1.0
    return {topic: float(weight or 0) / total for topic, weight in rows}


def seen_post_ids(db: Session, user: User | None) -> set[int]:
    if user is None:
        return set()
    rows = db.execute(
        select(Interaction.post_id).where(
            Interaction.user_id == user.id, Interaction.kind == "view"
        )
    ).all()
    return {row[0] for row in rows}


def _freshness(post: Post, now: datetime) -> float:
    hours = max((now - _aware(post.published_at)).total_seconds() / 3600.0, 0.0)
    return math.exp(-hours / FRESHNESS_HALF_LIFE_HOURS)


def _engagement(post: Post) -> float:
    return math.log1p(post.likes * 3 + post.views) / math.log(100)


def _capsule_bonus(post: Post) -> float:
    """Пост, пролежавший год, ценнее вчерашнего: log-шкала до ~1.0."""
    days = post.time_gap_days
    if days <= 0:
        return 0.0
    return min(math.log1p(days) / math.log(366), 1.2)


def _poll_bonus(poll: Poll | None, now: datetime) -> float:
    if poll is None:
        return 0.0
    if poll.status == PollStatus.OPEN:
        # Открытые предсказания — самый «кликабельный» контент.
        base = 0.8 + min(math.log1p(poll.total_votes) / math.log(50), 0.4)
        if _aware(poll.closes_at) - now < timedelta(days=2):
            base += 0.3  # скоро закрытие — торопим пользователя
        return base
    if poll.status == PollStatus.RESOLVED:
        return 0.5  # «а кто угадал?» — тоже интересно
    return 0.25


def score_post(
    post: Post,
    *,
    now: datetime,
    affinity: dict[str, float],
    seen: set[int],
    viewer: User | None,
) -> tuple[float, list[str]]:
    reasons: list[str] = []
    poll = post.poll

    freshness = _freshness(post, now)
    engagement = _engagement(post)
    capsule = _capsule_bonus(post)
    topic_score = affinity.get(post.topic or "", 0.0) if post.topic else 0.0
    poll_score = _poll_bonus(poll, now)

    score = (
        W_FRESHNESS * freshness
        + W_ENGAGEMENT * engagement
        + W_CAPSULE * capsule
        + W_TOPIC * topic_score
        + W_POLL * poll_score
    )

    if post.id in seen:
        score += P_SEEN
        reasons.append("Вы это уже видели")
    if viewer and post.author_id == viewer.id:
        score += P_OWN
        reasons.append("Ваша капсула")

    if capsule >= 0.5:
        years = post.time_gap_days / 365.0
        reasons.append(
            f"Капсула пролежала {years:.1f} г." if years >= 1
            else f"Капсула пролежала {post.time_gap_days:.0f} дн."
        )
    if poll is not None and poll.status == PollStatus.OPEN:
        reasons.append("Открытое предсказание — успейте проголосовать")
    elif poll is not None and poll.status == PollStatus.RESOLVED:
        reasons.append("Исход известен — проверьте, кто угадал")
    if topic_score > 0.1:
        reasons.append(f"Вам интересна тема «{post.topic}»")
    if freshness > 0.7 and not reasons:
        reasons.append("Только что раскрылось")
    if engagement > 0.5:
        reasons.append("Популярно у других")
    if not reasons:
        reasons.append("Из архива сообщества")

    return score, reasons[:3]


def build_feed(
    db: Session,
    viewer: User | None,
    *,
    limit: int = 20,
    offset: int = 0,
    topic: str | None = None,
    candidate_pool: int = 400,
) -> tuple[list[tuple[Post, float, list[str]]], int]:
    """Возвращает отранжированные посты и общее число кандидатов."""
    now = _now()

    stmt = (
        select(Post)
        .join(User, User.id == Post.author_id)
        .options(
            selectinload(Post.author),
            selectinload(Post.poll).selectinload(Poll.options),
        )
        .where(
            Post.published_at <= now,
            User.is_active.is_(True),
        )
    )
    # Посты невидимых профилей показываем только обезличенно — если автор
    # не выбрал анонимность, пост в общую ленту не попадает.
    stmt = stmt.where(
        (User.visibility != Visibility.INVISIBLE) | (Post.is_anonymous.is_(True))
    )
    if topic:
        stmt = stmt.where(Post.topic == topic)

    total = db.scalar(
        select(func.count()).select_from(stmt.order_by(None).subquery())
    ) or 0

    candidates = list(
        db.scalars(stmt.order_by(Post.published_at.desc()).limit(candidate_pool))
    )

    affinity = topic_affinity(db, viewer)
    seen = seen_post_ids(db, viewer)

    scored = [
        (post, *score_post(post, now=now, affinity=affinity, seen=seen, viewer=viewer))
        for post in candidates
    ]
    scored.sort(key=lambda item: (item[1], _aware(item[0].published_at)), reverse=True)

    # Разнообразие: не более 3 постов подряд одного автора в выдаче.
    diversified: list[tuple[Post, float, list[str]]] = []
    per_author: dict[int, int] = defaultdict(int)
    overflow: list[tuple[Post, float, list[str]]] = []
    for item in scored:
        author_id = item[0].author_id
        if per_author[author_id] < 3:
            diversified.append(item)
            per_author[author_id] += 1
        else:
            overflow.append(item)
    diversified.extend(overflow)

    return diversified[offset : offset + limit], total


def record_interaction(
    db: Session, user: User | None, post: Post, kind: str, weight: float = 1.0
) -> None:
    """Фиксирует сигнал и обновляет счётчики поста."""
    if kind == "view":
        post.views += 1
    elif kind == "like":
        post.likes += 1

    if user is not None:
        already = db.scalar(
            select(Interaction).where(
                Interaction.user_id == user.id,
                Interaction.post_id == post.id,
                Interaction.kind == kind,
            )
        )
        if already is None:
            db.add(
                Interaction(
                    user_id=user.id,
                    post_id=post.id,
                    kind=kind,
                    weight=weight,
                    topic=post.topic,
                )
            )

    post.hot_score = (
        W_ENGAGEMENT * _engagement(post) + W_FRESHNESS * _freshness(post, _now())
    )
    db.commit()
