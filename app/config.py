"""Настройки приложения (переменные окружения с префиксом IMMORTALITY_)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="IMMORTALITY_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Immortality"
    debug: bool = False
    # Название в шапке, подвале и <title>. По умолчанию берётся app_name,
    # но можно задать отдельно: IMMORTALITY_BRAND=...
    brand: str | None = None

    # Подпись под названием в шапке (index.html -> <title>).
    tagline: str = "запечатай будущее"

    # Адрес сайта для ссылок в письмах, которые рассылает фоновый планировщик
    # (у него нет входящего запроса, из которого можно взять базовый URL).
    public_base_url: str = "http://localhost:8000"

    # Ключ шифрования и подписи. В проде обязательно переопределить.
    secret_key: str = "dev-only-insecure-key-change-me-please-32ch"

    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'capsules.db'}"

    # Файлы
    data_dir: Path = BASE_DIR / "data"
    upload_dir: Path = BASE_DIR / "data" / "uploads"
    mail_outbox_dir: Path = BASE_DIR / "data" / "outbox"
    max_upload_bytes: int = 5 * 1024 * 1024  # 5 МБ, как в оригинале

    # Аутентификация
    access_token_ttl_minutes: int = 60 * 24 * 14

    # Планировщик вскрытия капсул
    scheduler_enabled: bool = True
    scheduler_interval_seconds: float = 5.0
    scheduler_batch_size: int = 100
    max_delivery_attempts: int = 5

    # Почта
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    mail_from: str = "capsule@immortality.local"

    # Ограничения капсул
    max_title_length: int = 200
    max_body_length: int = 20000
    max_future_days: int = 365 * 100  # «от 1 часа до 100 лет»
    min_future_seconds: int = 60
    max_observers_free: int = 50
    max_observers_vip: int = 500

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host)

    @property
    def brand_name(self) -> str:
        """Бренд, который видит пользователь (шапка, подвал, <title>, Swagger)."""
        return (self.brand or self.app_name).strip() or "Immortality"

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.upload_dir, self.mail_outbox_dir):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings


settings = get_settings()
