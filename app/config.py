"""Конфигурация приложения (12-factor: всё через переменные окружения)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="IMMORTALITY_", extra="ignore")

    app_name: str = "Web Immortality"
    debug: bool = True

    # ── Безопасность ────────────────────────────────────────────────────────
    # В проде обязательно задать IMMORTALITY_SECRET_KEY (>=32 символов).
    secret_key: str = "dev-only-insecure-secret-change-me-please-32+"
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 60 * 12

    # ── Хранилище ───────────────────────────────────────────────────────────
    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'immortality.db'}"

    # ── Планировщик отложенной доставки ─────────────────────────────────────
    scheduler_enabled: bool = True
    scheduler_interval_seconds: float = 5.0
    scheduler_batch_size: int = 100
    max_delivery_attempts: int = 5

    # ── Почта ───────────────────────────────────────────────────────────────
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    mail_from: str = "capsule@web-immortality.local"
    # Если SMTP не настроен, письма складываются сюда (dev-режим).
    mail_outbox_dir: Path = BASE_DIR / "data" / "outbox"

    # ── Лимиты ──────────────────────────────────────────────────────────────
    max_body_length: int = 20_000
    max_future_days: int = 365 * 100  # капсулы времени вплоть до 100 лет

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)
    settings.mail_outbox_dir.mkdir(parents=True, exist_ok=True)
    return settings


settings = get_settings()
