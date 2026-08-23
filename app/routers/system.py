"""Служебные эндпоинты: health-check и ручной запуск планировщика."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import DeliveryStatus, Message, Poll, Post, User
from ..services.delivery import run_maintenance
from ..services.scheduler import scheduler

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    return {
        "status": "ok",
        "time": datetime.now(timezone.utc).isoformat(),
        "scheduler_running": scheduler._task is not None and not scheduler._task.done(),
        "scheduler_ticks": scheduler.ticks,
        "smtp_configured": settings.smtp_configured,
        "counters": {
            "users": db.scalar(select(func.count()).select_from(User)) or 0,
            "messages": db.scalar(select(func.count()).select_from(Message)) or 0,
            "scheduled": db.scalar(
                select(func.count()).select_from(Message).where(
                    Message.status == DeliveryStatus.SCHEDULED
                )
            ) or 0,
            "posts": db.scalar(select(func.count()).select_from(Post)) or 0,
            "polls": db.scalar(select(func.count()).select_from(Poll)) or 0,
        },
    }


@router.post("/admin/run-scheduler")
def run_scheduler_now(db: Session = Depends(get_db)) -> dict:
    """Синхронный прогон доставки — удобно для тестов и демо."""
    return run_maintenance(db)
