"""Главная страница, блог, контакты, служебные эндпоинты."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import BlogPost, Capsule, CapsuleStatus, ContactMessage, Privacy, User
from ..schemas import (
    BlogPostOut,
    CaptchaOut,
    ContactCreate,
    HomeOut,
    StatsOut,
    TimelineDay,
)
from ..services.capsules import process_due_capsules, serialize_capsule, site_stats, upcoming_timeline
from ..services.captcha import new_captcha, verify_captcha
from ..services.scheduler import scheduler
from ..services.security import get_optional_user

router = APIRouter(prefix="/api", tags=["site"])


@router.get("/home", response_model=HomeOut)
def home(
    db: Session = Depends(get_db), viewer: User | None = Depends(get_optional_user)
) -> HomeOut:
    """Всё для главной: счётчики, календарь вскрытий, свежие и избранные капсулы."""
    recent = db.scalars(
        select(Capsule)
        .where(Capsule.privacy == Privacy.PUBLIC, Capsule.status == CapsuleStatus.OPENED)
        .order_by(Capsule.opened_at.desc(), Capsule.id.desc())
        .limit(6)
    ).all()
    featured = db.scalars(
        select(Capsule)
        .where(Capsule.privacy == Privacy.PUBLIC, Capsule.is_featured.is_(True))
        .order_by(Capsule.open_at.asc())
        .limit(4)
    ).all()

    return HomeOut(
        stats=StatsOut(**site_stats(db)),
        timeline=[TimelineDay(**row) for row in upcoming_timeline(db)],
        recent=[serialize_capsule(c, viewer=viewer, db=db) for c in recent],
        featured=[serialize_capsule(c, viewer=viewer, db=db) for c in featured],
    )


@router.get("/stats", response_model=StatsOut)
def stats(db: Session = Depends(get_db)) -> StatsOut:
    return StatsOut(**site_stats(db))


# --- Блог -------------------------------------------------------------------

@router.get("/blog", response_model=list[BlogPostOut])
def blog_list(db: Session = Depends(get_db)) -> list[BlogPostOut]:
    rows = db.scalars(select(BlogPost).order_by(BlogPost.published_at.desc())).all()
    return [
        BlogPostOut(
            slug=p.slug,
            title=p.title,
            excerpt=p.excerpt,
            image_path=p.image_path,
            published_at=p.published_at,
        )
        for p in rows
    ]


@router.get("/blog/{slug}", response_model=BlogPostOut)
def blog_detail(slug: str, db: Session = Depends(get_db)) -> BlogPostOut:
    post = db.scalar(select(BlogPost).where(BlogPost.slug == slug))
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")
    return BlogPostOut(
        slug=post.slug,
        title=post.title,
        excerpt=post.excerpt,
        body=post.body,
        image_path=post.image_path,
        published_at=post.published_at,
    )


# --- Контакты ---------------------------------------------------------------

@router.get("/captcha", response_model=CaptchaOut)
def captcha() -> CaptchaOut:
    captcha_id, question = new_captcha()
    return CaptchaOut(captcha_id=captcha_id, question=question)


@router.post("/contact", status_code=status.HTTP_201_CREATED)
def contact(payload: ContactCreate, db: Session = Depends(get_db)) -> dict[str, str]:
    if not verify_captcha(payload.captcha_id, payload.captcha_answer):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Неверный ответ на проверочный вопрос")

    db.add(
        ContactMessage(
            name=payload.name,
            email_encrypted=payload.email,
            subject=payload.subject,
            body=payload.body,
        )
    )
    db.commit()
    return {"status": "ok", "detail": "Сообщение отправлено"}


# --- Служебное --------------------------------------------------------------

@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, object]:
    return {
        "status": "ok",
        "time": datetime.now(timezone.utc).isoformat(),
        "scheduler_running": scheduler.running,
        "scheduler_ticks": scheduler.ticks,
        "smtp_configured": settings.smtp_configured,
        "counters": site_stats(db),
    }


@router.post("/admin/run-scheduler")
def run_scheduler(request: Request, db: Session = Depends(get_db)) -> dict[str, int]:
    """Синхронно вскрыть созревшие капсулы — для тестов и демонстрации."""
    base = str(request.base_url).rstrip("/")
    return process_due_capsules(db, base_url=base)
