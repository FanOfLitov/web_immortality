"""Фоновый планировщик: каждые N секунд доставляет созревшие капсулы."""
from __future__ import annotations

import asyncio
import logging

from ..config import settings
from ..db import SessionLocal
from .delivery import run_maintenance

logger = logging.getLogger(__name__)


class CapsuleScheduler:
    def __init__(self, interval: float | None = None) -> None:
        self.interval = interval or settings.scheduler_interval_seconds
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()
        self.ticks = 0
        self.last_stats: dict[str, int] = {}

    async def _loop(self) -> None:
        logger.info("Планировщик капсул запущен (интервал %.1f с)", self.interval)
        while not self._stopping.is_set():
            try:
                # Блокирующий SQLAlchemy — в отдельном потоке, чтобы не держать loop.
                stats = await asyncio.to_thread(self._tick)
                self.ticks += 1
                if stats.get("processed") or stats.get("polls_closed"):
                    self.last_stats = stats
                    logger.info("Тик планировщика: %s", stats)
            except Exception:  # noqa: BLE001 — цикл не должен умирать
                logger.exception("Ошибка в цикле планировщика")
            try:
                await asyncio.wait_for(self._stopping.wait(), timeout=self.interval)
            except asyncio.TimeoutError:
                continue
        logger.info("Планировщик остановлен")

    @staticmethod
    def _tick() -> dict[str, int]:
        db = SessionLocal()
        try:
            return run_maintenance(db)
        finally:
            db.close()

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stopping.clear()
            self._task = asyncio.create_task(self._loop(), name="capsule-scheduler")

    async def stop(self) -> None:
        self._stopping.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()
        self._task = None


scheduler = CapsuleScheduler()
