"""Общие фикстуры: изолированная БД в файле tmp + TestClient."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Настраиваем окружение ДО импорта приложения.
_tmpdir = tempfile.mkdtemp(prefix="immortality-tests-")
os.environ["IMMORTALITY_DATABASE_URL"] = f"sqlite:///{Path(_tmpdir) / 'test.db'}"
os.environ["IMMORTALITY_SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ["IMMORTALITY_SCHEDULER_ENABLED"] = "false"
os.environ["IMMORTALITY_MAIL_OUTBOX_DIR"] = str(Path(_tmpdir) / "outbox")

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_user(client):
    """Создаёт пользователя и возвращает (данные, заголовки авторизации)."""
    counter = {"n": 0}

    def _make(handle: str | None = None, **overrides):
        counter["n"] += 1
        n = counter["n"]
        payload = {
            "handle": handle or f"user{n}",
            "email": overrides.pop("email", f"user{n}@example.com"),
            "password": overrides.pop("password", "super-secret-123"),
            "display_name": overrides.pop("display_name", f"User {n}"),
        }
        response = client.post("/api/auth/register", json=payload)
        assert response.status_code == 201, response.text
        data = response.json()
        headers = {"Authorization": f"Bearer {data['access_token']}"}
        # TestClient хранит cookie между запросами — чистим, чтобы тесты
        # проверяли именно Bearer-авторизацию.
        client.cookies.clear()
        return payload, headers

    return _make
