"""Бизнес-логика капсул: вскрытие, сериализация, витрины."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Capsule, CapsuleStatus, Comment, Observer, Privacy, User, rank_for
from ..schemas import CapsuleOut
from .mailer import MailError, render_observer_email, render_owner_email, send_email

logger = logging.getLogger("capsules")

PUBLIC_BASE_URL = "/c/"


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def capsule_url(slug: str) -> str:
    return f"{PUBLIC_BASE_URL}{slug}"


def serialize_capsule(
    capsule: Capsule,
    *,
    viewer: User | None = None,
    manage_token_ok: bool = False,
    db: Session | None = None,
) -> CapsuleOut:
    """Собирает ответ API. Тело отдаётся только после вскрытия (или владельцу)."""
    now = datetime.now(timezone.utc)
    open_at = _aware(capsule.open_at) or now

    is_owner = bool(viewer and capsule.owner_id and viewer.id == capsule.owner_id)
    can_manage = is_owner or manage_token_ok
    revealed = capsule.status is CapsuleStatus.OPENED

    comment_count = 0
    if db is not None:
        comment_count = int(
            db.scalar(select(func.count(Comment.id)).where(Comment.capsule_id == capsule.id)) or 0
        )

    owner_handle = None
    if capsule.owner_id and db is not None:
        owner = db.get(User, capsule.owner_id)
        owner_handle = owner.handle if owner else None

    return CapsuleOut(
        slug=capsule.slug,
        title=capsule.title,
        # Содержимое скрыто, пока не наступила дата: это главное обещание сервиса.
        body=capsule.body if (revealed or can_manage) else None,
        is_sealed=not revealed,
        status=capsule.status,
        privacy=capsule.privacy,
        owner_name=capsule.owner_name,
        owner_handle=owner_handle,
        category=capsule.category,
        image_url=f"/media/{capsule.image_path}" if capsule.image_path else None,
        sealed_at=_aware(capsule.sealed_at) or now,
        open_at=open_at,
        opened_at=_aware(capsule.opened_at),
        seconds_remaining=max(0, int((open_at - now).total_seconds())),
        views=capsule.views,
        observer_count=capsule.observer_count,
        rank=rank_for(capsule.observer_count),
        is_featured=capsule.is_featured,
        dogecoin_protected=capsule.dogecoin_protected,
        can_manage=can_manage,
        comment_count=comment_count,
    )


def open_capsule(db: Session, capsule: Capsule, *, base_url: str = "") -> dict[str, int]:
    """Вскрывает капсулу и рассылает уведомления владельцу и наблюдателям."""
    if capsule.status is CapsuleStatus.OPENED:
        return {"notified": 0, "failed": 0}

    capsule.status = CapsuleStatus.OPENED
    capsule.opened_at = datetime.now(timezone.utc)

    url = f"{base_url}{capsule_url(capsule.slug)}"
    sealed_at = _aware(capsule.sealed_at) or datetime.now(timezone.utc)
    notified = 0
    failed = 0

    if capsule.notify_email_encrypted:
        subject, text = render_owner_email(capsule.title, url, sealed_at, capsule.body)
        try:
            send_email(capsule.notify_email_encrypted, subject, text)
            notified += 1
        except MailError as exc:
            failed += 1
            capsule.last_error = f"owner: {exc}"
            logger.warning("Не удалось уведомить владельца капсулы %s: %s", capsule.slug, exc)

    observers = db.scalars(
        select(Observer).where(Observer.capsule_id == capsule.id, Observer.notified_at.is_(None))
    ).all()
    for observer in observers:
        subject, text = render_observer_email(
            capsule.title, url, capsule.owner_name, sealed_at
        )
        try:
            send_email(observer.email_encrypted, subject, text)
            observer.notified_at = datetime.now(timezone.utc)
            notified += 1
        except MailError as exc:
            failed += 1
            capsule.last_error = f"observer {observer.id}: {exc}"
            logger.warning("Не удалось уведомить наблюдателя %s: %s", observer.id, exc)

    if failed:
        capsule.delivery_attempts += 1
        if capsule.delivery_attempts >= settings.max_delivery_attempts:
            capsule.last_error = (capsule.last_error or "") + " | превышено число попыток"

    db.flush()
    return {"notified": notified, "failed": failed}


def process_due_capsules(db: Session, *, base_url: str = "", limit: int | None = None) -> dict[str, int]:
    """Вскрывает все капсулы, у которых наступила дата."""
    now = datetime.now(timezone.utc)
    batch = limit or settings.scheduler_batch_size

    due = db.scalars(
        select(Capsule)
        .where(Capsule.status == CapsuleStatus.SEALED, Capsule.open_at <= now)
        .order_by(Capsule.open_at)
        .limit(batch)
    ).all()

    stats = {"processed": 0, "opened": 0, "notified": 0, "failed": 0}
    for capsule in due:
        result = open_capsule(db, capsule, base_url=base_url)
        stats["processed"] += 1
        stats["opened"] += 1
        stats["notified"] += result["notified"]
        stats["failed"] += result["failed"]

    if stats["processed"]:
        db.commit()
    return stats


def site_stats(db: Session) -> dict[str, int]:
    total = int(db.scalar(select(func.count(Capsule.id))) or 0)
    opened = int(
        db.scalar(select(func.count(Capsule.id)).where(Capsule.status == CapsuleStatus.OPENED)) or 0
    )
    observers = int(db.scalar(select(func.count(Observer.id))) or 0)
    return {
        "total": total,
        "sealed": total - opened,
        "opened": opened,
        "observers": observers,
    }


def upcoming_timeline(db: Session, *, days_limit: int = 100) -> list[dict[str, object]]:
    """Ближайшие вскрытия, сгруппированные по дням (как календарь на главной)."""
    now = datetime.now(timezone.utc)
    rows = db.execute(
        select(Capsule.open_at)
        .where(
            Capsule.status == CapsuleStatus.SEALED,
            Capsule.privacy == Privacy.PUBLIC,
            Capsule.open_at > now,
        )
        .order_by(Capsule.open_at)
    ).all()

    buckets: dict[str, int] = {}
    for (open_at,) in rows:
        key = (_aware(open_at) or now).strftime("%Y-%m-%d")
        buckets[key] = buckets.get(key, 0) + 1

    return [
        {"date": day, "count": count}
        for day, count in sorted(buckets.items())[:days_limit]
    ]
