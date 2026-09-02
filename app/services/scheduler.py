"""Фоновый планировщик вскрытия капсул."""
from __future__ import annotations

import asyncio
import logging

from ..config import settings
from ..db import session_scope
from .capsules import process_due_capsules

logger = logging.getLogger("scheduler")


class CapsuleScheduler:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()
        self.ticks = 0
        self.last_stats: dict[str, int] = {}

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def _tick(self) -> dict[str, int]:
        with session_scope() as db:
            return process_due_capsules(db, base_url=settings.public_base_url.rstrip("/"))

    async def _loop(self) -> None:
        interval = max(1.0, settings.scheduler_interval_seconds)
        while not self._stopping.is_set():
            try:
                # Работа с БД блокирующая — уводим в поток, чтобы не держать event loop.
                stats = await asyncio.to_thread(self._tick)
                self.ticks += 1
                if stats.get("processed"):
                    self.last_stats = stats
                    logger.info("Вскрыто капсул: %s", stats)
            except Exception:  # noqa: BLE001 — цикл не должен умирать
                logger.exception("Ошибка планировщика")

            try:
                await asyncio.wait_for(self._stopping.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    def start(self) -> None:
        if not settings.scheduler_enabled or self.running:
            return
        self._stopping.clear()
        self._task = asyncio.create_task(self._loop())
        logger.info("Планировщик запущен (интервал %.1f с)", settings.scheduler_interval_seconds)

    async def stop(self) -> None:
        if self._task is None:
            return
        self._stopping.set()
        self._task.cancel()
        try:
            await self._task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass
        self._task = None
        logger.info("Планировщик остановлен")


scheduler = CapsuleScheduler()
