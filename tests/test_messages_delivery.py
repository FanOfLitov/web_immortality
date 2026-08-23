"""Тесты отложенной доставки: личные сообщения, почта, стена."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from app.config import settings


def in_future(seconds: int = 3600) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()


def in_past_due(client) -> str:
    """Дата в ближайшем будущем — станет «созревшей» после сдвига в БД."""
    return (datetime.now(timezone.utc) + timedelta(seconds=2)).isoformat()


def make_due(public_id: str) -> None:
    """Сдвигаем deliver_at в прошлое напрямую в БД (эмуляция хода времени)."""
    from sqlalchemy import select

    from app.db import session_scope
    from app.models import Message

    with session_scope() as db:
        msg = db.scalar(select(Message).where(Message.public_id == public_id))
        msg.deliver_at = datetime.now(timezone.utc) - timedelta(seconds=1)


def test_scheduled_message_is_sealed_until_delivery(client, make_user):
    _, sender = make_user("writer")
    _, recipient = make_user("reader")

    r = client.post(
        "/api/messages",
        headers=sender,
        json={
            "kind": "direct",
            "recipient_handle": "reader",
            "subject": "Привет из 2026",
            "body": "Надеюсь, ты дочитал до конца",
            "deliver_at": in_future(),
        },
    )
    assert r.status_code == 201
    public_id = r.json()["public_id"]
    assert r.json()["status"] == "scheduled"

    # Получатель пока ничего не видит.
    inbox = client.get("/api/messages/inbox", headers=recipient).json()
    assert inbox == []

    # Даже заглянув напрямую — тело запечатано.
    peek = client.get(f"/api/messages/{public_id}", headers=recipient).json()
    assert peek["is_sealed"] is True
    assert peek["body"] is None

    # Автор своё письмо видит всегда.
    own = client.get(f"/api/messages/{public_id}", headers=sender).json()
    assert own["body"] == "Надеюсь, ты дочитал до конца"

    # Время пришло.
    make_due(public_id)
    stats = client.post("/api/admin/run-scheduler").json()
    assert stats["delivered"] == 1

    inbox = client.get("/api/messages/inbox", headers=recipient).json()
    assert len(inbox) == 1
    assert inbox[0]["body"] == "Надеюсь, ты дочитал до конца"
    assert inbox[0]["is_sealed"] is False


def test_email_capsule_written_to_outbox(client, make_user):
    _, sender = make_user("mailer_user")
    before = set(settings.mail_outbox_dir.glob("*.json"))

    r = client.post(
        "/api/messages",
        headers=sender,
        json={
            "kind": "email",
            "recipient_email": "future-me@example.com",
            "subject": "Письмо в будущее",
            "body": "Не забудь про пенсию",
            "deliver_at": in_future(),
        },
    )
    assert r.status_code == 201
    make_due(r.json()["public_id"])

    stats = client.post("/api/admin/run-scheduler").json()
    assert stats["delivered"] == 1

    new_files = set(settings.mail_outbox_dir.glob("*.json")) - before
    assert len(new_files) == 1
    letter = json.loads(next(iter(new_files)).read_text(encoding="utf-8"))
    assert letter["to"] == "future-me@example.com"
    assert letter["subject"] == "Письмо в будущее"
    assert "Не забудь про пенсию" in letter["body"]


def test_anonymous_email_hides_sender(client, make_user):
    _, sender = make_user("secretive")
    before = set(settings.mail_outbox_dir.glob("*.json"))
    r = client.post(
        "/api/messages",
        headers=sender,
        json={
            "kind": "email",
            "recipient_email": "someone@example.com",
            "body": "Аноним из прошлого",
            "deliver_at": in_future(),
            "is_anonymous": True,
        },
    )
    make_due(r.json()["public_id"])
    client.post("/api/admin/run-scheduler")

    new_files = set(settings.mail_outbox_dir.glob("*.json")) - before
    letter = json.loads(next(iter(new_files)).read_text(encoding="utf-8"))
    assert "Аноним" in letter["body"]
    assert "secretive" not in letter["body"]


def test_wall_capsule_becomes_post(client, make_user):
    _, author = make_user("bettor")
    r = client.post(
        "/api/messages",
        headers=author,
        json={
            "kind": "wall",
            "topic": "спорт",
            "body": "Ставлю 5000 на победу в финале",
            "deliver_at": in_future(),
        },
    )
    make_due(r.json()["public_id"])

    # До доставки ленты нет.
    assert client.get("/api/feed").json()["total"] == 0

    client.post("/api/admin/run-scheduler")

    feed = client.get("/api/feed").json()
    assert feed["total"] == 1
    post = feed["items"][0]["post"]
    assert post["body"] == "Ставлю 5000 на победу в финале"
    assert post["topic"] == "спорт"


def test_cancel_scheduled_message(client, make_user):
    _, sender = make_user("regretful")
    _, other = make_user("bystander")
    r = client.post(
        "/api/messages",
        headers=sender,
        json={"kind": "wall", "body": "передумал", "deliver_at": in_future()},
    )
    pid = r.json()["public_id"]

    # Посторонний отменить не может.
    assert client.delete(f"/api/messages/{pid}", headers=other).status_code == 403

    cancelled = client.delete(f"/api/messages/{pid}", headers=sender)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    make_due(pid)
    stats = client.post("/api/admin/run-scheduler").json()
    assert stats["processed"] == 0
    assert client.get("/api/feed").json()["total"] == 0

    # Повторная отмена невозможна.
    assert client.delete(f"/api/messages/{pid}", headers=sender).status_code == 409


def test_delivery_is_idempotent(client, make_user):
    """Повторный прогон планировщика не создаёт дублей постов."""
    _, author = make_user("once")
    r = client.post(
        "/api/messages",
        headers=author,
        json={"kind": "wall", "body": "один раз", "deliver_at": in_future()},
    )
    make_due(r.json()["public_id"])

    for _ in range(3):
        client.post("/api/admin/run-scheduler")

    assert client.get("/api/feed").json()["total"] == 1


def test_deliver_at_must_be_in_future(client, make_user):
    _, sender = make_user("timelord")
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    r = client.post(
        "/api/messages",
        headers=sender,
        json={"kind": "wall", "body": "в прошлое нельзя", "deliver_at": past},
    )
    assert r.status_code == 422


def test_direct_message_requires_existing_recipient(client, make_user):
    _, sender = make_user("sender_x")
    r = client.post(
        "/api/messages",
        headers=sender,
        json={"kind": "direct", "recipient_handle": "nobody", "body": "?",
              "deliver_at": in_future()},
    )
    assert r.status_code == 404


def test_thread_hides_undelivered_from_peer(client, make_user):
    _, a = make_user("peer_a")
    _, b = make_user("peer_b")
    client.post(
        "/api/messages",
        headers=a,
        json={"kind": "direct", "recipient_handle": "peer_b", "body": "секрет",
              "deliver_at": in_future()},
    )
    thread_b = client.get("/api/messages/threads/peer_a", headers=b).json()
    assert thread_b == []

    thread_a = client.get("/api/messages/threads/peer_b", headers=a).json()
    assert len(thread_a) == 1


def test_read_receipt_set_on_open(client, make_user):
    _, sender = make_user("s_read")
    _, recipient = make_user("r_read")
    r = client.post(
        "/api/messages",
        headers=sender,
        json={"kind": "direct", "recipient_handle": "r_read", "body": "прочти",
              "deliver_at": in_future()},
    )
    pid = r.json()["public_id"]
    make_due(pid)
    client.post("/api/admin/run-scheduler")

    assert client.get(f"/api/messages/{pid}", headers=recipient).json()["read_at"] is not None
