"""Общие фикстуры. Переменные окружения задаём до импорта приложения."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Iterator

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="timecapsule-tests-"))

os.environ["IMMORTALITY_DATABASE_URL"] = f"sqlite:///{_TMP / 'test.db'}"
os.environ["IMMORTALITY_SECRET_KEY"] = "test-secret-key-for-unit-tests-0123456789"
os.environ["IMMORTALITY_SCHEDULER_ENABLED"] = "false"
os.environ["IMMORTALITY_MAIL_OUTBOX_DIR"] = str(_TMP / "outbox")
os.environ["IMMORTALITY_UPLOAD_DIR"] = str(_TMP / "uploads")
os.environ["IMMORTALITY_DATA_DIR"] = str(_TMP)
os.environ["IMMORTALITY_DEBUG"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db() -> Iterator[None]:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client() -> Iterator[TestClient]:
    # Контекстный менеджер обязателен: иначе не отработает lifespan.
    with TestClient(app) as c:
        yield c


@pytest.fixture
def outbox_dir() -> Path:
    path = _TMP / "outbox"
    path.mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture
def make_user(client: TestClient):
    """Регистрирует пользователя и возвращает заголовки с Bearer-токеном."""
    counter = {"n": 0}

    def _make(handle: str | None = None, password: str = "sup3r-secret-pass"):
        counter["n"] += 1
        handle = handle or f"user{counter['n']}"
        response = client.post(
            "/api/auth/register",
            json={
                "handle": handle,
                "email": f"{handle}@example.com",
                "password": password,
                "display_name": handle.capitalize(),
            },
        )
        assert response.status_code == 201, response.text
        token = response.json()["access_token"]
        client.cookies.clear()  # изолируем запросы: авторизация только через заголовок
        return {"headers": {"Authorization": f"Bearer {token}"}, "handle": handle}

    return _make
