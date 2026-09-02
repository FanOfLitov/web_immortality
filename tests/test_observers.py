"""Наблюдатели, ранги и уведомления при вскрытии."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from app.config import settings


def _make(client, **overrides) -> dict:
    payload = {
        "title": "Затмение 2027",
        "body": "Полное солнечное затмение над Европой",
        "open_at": (datetime.now(timezone.utc) + timedelta(days=5)).isoformat(),
        "privacy": "public",
        "owner_name": "Астроном",
    }
    payload.update(overrides)
    response = client.post("/api/capsules", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _force_due(slug: str) -> None:
    db_path = settings.database_url.replace("sqlite:///", "")
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(sep=" ")
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE capsules SET open_at = ? WHERE slug = ?", (past, slug))
        conn.commit()


def test_anyone_can_become_observer(client):
    slug = _make(client)["slug"]
    response = client.post(
        f"/api/capsules/{slug}/observers", json={"email": "watcher@example.com"}
    )
    assert response.status_code == 201
    body = response.json()
    assert body["observing"] is True
    assert body["observer_count"] == 1


def test_observer_is_not_duplicated(client):
    slug = _make(client)["slug"]
    for _ in range(3):
        client.post(f"/api/capsules/{slug}/observers", json={"email": "same@example.com"})

    assert client.get(f"/api/capsules/{slug}").json()["observer_count"] == 1


def test_rank_grows_with_observers(client):
    slug = _make(client)["slug"]
    assert client.get(f"/api/capsules/{slug}").json()["rank"] == "dust"

    for i in range(5):
        client.post(f"/api/capsules/{slug}/observers", json={"email": f"o{i}@example.com"})

    assert client.get(f"/api/capsules/{slug}").json()["rank"] == "stone"


def test_cannot_observe_opened_capsule(client):
    created = _make(client)
    _force_due(created["slug"])
    client.post("/api/admin/run-scheduler")

    response = client.post(
        f"/api/capsules/{created['slug']}/observers", json={"email": "late@example.com"}
    )
    assert response.status_code == 409


def test_observers_and_owner_get_email_on_open(client, outbox_dir):
    for old in outbox_dir.glob("*.json"):
        old.unlink()

    created = _make(client, notify_email="owner@example.com")
    slug = created["slug"]
    client.post(f"/api/capsules/{slug}/observers", json={"email": "watcher@example.com"})

    _force_due(slug)
    stats = client.post("/api/admin/run-scheduler").json()
    assert stats["notified"] == 2, "письмо владельцу и письмо наблюдателю"

    letters = [json.loads(p.read_text(encoding="utf-8")) for p in outbox_dir.glob("*.json")]
    recipients = {letter["to"] for letter in letters}
    assert recipients == {"owner@example.com", "watcher@example.com"}

    owner_letter = next(l for l in letters if l["to"] == "owner@example.com")
    assert "Полное солнечное затмение" in owner_letter["body"], "владельцу шлём содержимое"

    watcher_letter = next(l for l in letters if l["to"] == "watcher@example.com")
    assert "Полное солнечное затмение" not in watcher_letter["body"], (
        "наблюдателю — только уведомление со ссылкой, без содержимого"
    )
    assert f"/c/{slug}" in watcher_letter["body"]


def test_observer_email_encrypted_at_rest(client):
    slug = _make(client)["slug"]
    client.post(f"/api/capsules/{slug}/observers", json={"email": "hidden@example.com"})

    db_path = settings.database_url.replace("sqlite:///", "")
    with sqlite3.connect(db_path) as conn:
        dump = "\n".join(conn.iterdump())

    assert "hidden@example.com" not in dump
