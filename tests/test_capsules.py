"""Ядро сервиса: создание капсул, запечатывание, вскрытие, удаление."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from app.config import settings


def future(**kwargs) -> str:
    return (datetime.now(timezone.utc) + timedelta(**kwargs)).isoformat()


def past_ready() -> str:
    """Дата чуть в будущем, чтобы пройти валидацию, но сразу созреть."""
    return (datetime.now(timezone.utc) + timedelta(seconds=61)).isoformat()


def make_capsule(client, **overrides) -> dict:
    payload = {
        "title": "Мой прогноз",
        "body": "Через год я пробегу марафон",
        "open_at": future(days=30),
        "privacy": "public",
        "owner_name": "Аноним",
    }
    payload.update(overrides)
    response = client.post("/api/capsules", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_capsule_created_without_registration(client):
    """Главная фича оригинала: капсула создаётся без аккаунта."""
    data = make_capsule(client)
    assert len(data["slug"]) == 32
    assert data["url"].endswith(f"/c/{data['slug']}")
    assert data["manage_token"], "анонимный автор должен получить токен управления"


def test_sealed_capsule_hides_body(client):
    slug = make_capsule(client)["slug"]
    body = client.get(f"/api/capsules/{slug}").json()

    assert body["is_sealed"] is True
    assert body["body"] is None, "содержимое не должно раскрываться до срока"
    assert body["title"] == "Мой прогноз"
    assert body["seconds_remaining"] > 0


def test_capsule_opens_when_due(client):
    slug = make_capsule(client, open_at=past_ready())["slug"]

    # Дата ещё не наступила.
    assert client.get(f"/api/capsules/{slug}").json()["is_sealed"] is True

    _force_due(slug)
    stats = client.post("/api/admin/run-scheduler").json()
    assert stats["opened"] == 1

    body = client.get(f"/api/capsules/{slug}").json()
    assert body["is_sealed"] is False
    assert body["body"] == "Через год я пробегу марафон"
    assert body["opened_at"] is not None


def test_owner_can_read_own_sealed_capsule(client, make_user):
    user = make_user()
    slug = client.post(
        "/api/capsules",
        json={"title": "Личное", "body": "секрет", "open_at": future(days=10)},
        headers=user["headers"],
    ).json()["slug"]

    mine = client.get(f"/api/capsules/{slug}", headers=user["headers"]).json()
    assert mine["body"] == "секрет", "владелец видит своё содержимое"
    assert mine["can_manage"] is True

    stranger = client.get(f"/api/capsules/{slug}").json()
    assert stranger["body"] is None


def test_open_date_must_be_in_future(client):
    response = client.post(
        "/api/capsules",
        json={
            "title": "Прошлое",
            "body": "нельзя",
            "open_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
        },
    )
    assert response.status_code == 422


def test_open_date_limited_to_100_years(client):
    response = client.post(
        "/api/capsules",
        json={"title": "Далеко", "body": "нельзя", "open_at": future(days=365 * 101)},
    )
    assert response.status_code == 422


def test_private_capsule_hidden_from_showcase_but_open_by_link(client):
    slug = make_capsule(client, privacy="private", title="Только по ссылке")["slug"]
    _force_due(slug)
    client.post("/api/admin/run-scheduler")

    listed = client.get("/api/capsules", params={"state": "opened"}).json()
    assert all(item["slug"] != slug for item in listed["items"])

    direct = client.get(f"/api/capsules/{slug}")
    assert direct.status_code == 200, "ссылка и есть ключ доступа"
    assert direct.json()["is_sealed"] is False


def test_delete_requires_manage_token(client):
    created = make_capsule(client)
    slug = created["slug"]

    assert client.delete(f"/api/capsules/{slug}").status_code == 403

    ok = client.delete(
        f"/api/capsules/{slug}", headers={"X-Manage-Token": created["manage_token"]}
    )
    assert ok.status_code == 204
    assert client.get(f"/api/capsules/{slug}").status_code == 404


def test_opened_capsule_cannot_be_deleted(client):
    created = make_capsule(client, open_at=past_ready())
    _force_due(created["slug"])
    client.post("/api/admin/run-scheduler")

    response = client.delete(
        f"/api/capsules/{created['slug']}",
        headers={"X-Manage-Token": created["manage_token"]},
    )
    assert response.status_code == 409


def test_views_are_counted(client):
    slug = make_capsule(client)["slug"]
    for _ in range(3):
        client.get(f"/api/capsules/{slug}")
    assert client.get(f"/api/capsules/{slug}").json()["views"] == 4


def test_capsule_body_encrypted_at_rest(client):
    """В файле БД не должно быть открытого текста капсулы."""
    secret = "совершенно-секретное-предсказание-42"
    make_capsule(client, body=secret, title=secret)

    db_path = settings.database_url.replace("sqlite:///", "")
    with sqlite3.connect(db_path) as conn:
        dump = "\n".join(line for line in conn.iterdump())

    assert secret not in dump, "содержимое капсулы обязано храниться зашифрованным"


def _force_due(slug: str) -> None:
    """Сдвигает дату вскрытия в прошлое напрямую в БД."""
    db_path = settings.database_url.replace("sqlite:///", "")
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(sep=" ")
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE capsules SET open_at = ? WHERE slug = ?", (past, slug))
        conn.commit()
