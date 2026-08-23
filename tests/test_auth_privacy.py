"""Тесты аутентификации, шифрования и приватности профилей."""
from __future__ import annotations

import sqlite3
from urllib.parse import urlparse

from app.config import settings


def _db_path() -> str:
    return urlparse(settings.database_url).path


def test_register_and_login(client, make_user):
    payload, headers = make_user("alice", email="alice@example.com")

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["handle"] == "alice"
    assert me.json()["email"] == "alice@example.com"

    # Вход по handle и по e-mail.
    for login in ("alice", "alice@example.com"):
        r = client.post("/api/auth/login", json={"login": login, "password": payload["password"]})
        assert r.status_code == 200, login

    bad = client.post("/api/auth/login", json={"login": "alice", "password": "wrong"})
    assert bad.status_code == 401


def test_duplicate_registration_rejected(client, make_user):
    make_user("bob", email="bob@example.com")
    r = client.post(
        "/api/auth/register",
        json={"handle": "bob", "email": "other@example.com", "password": "x" * 10, "display_name": "B"},
    )
    assert r.status_code == 409
    r2 = client.post(
        "/api/auth/register",
        json={"handle": "bob2", "email": "bob@example.com", "password": "x" * 10, "display_name": "B"},
    )
    assert r2.status_code == 409


def test_sensitive_fields_encrypted_at_rest(client, make_user):
    """Главное требование: в файле БД нет открытых персональных данных."""
    make_user("carol", email="carol-secret@example.com", display_name="Carol Secret")

    conn = sqlite3.connect(_db_path())
    row = conn.execute(
        "SELECT email_encrypted, display_name_encrypted, email_index FROM users WHERE handle='carol'"
    ).fetchone()
    conn.close()

    stored_email, stored_name, email_index = row
    assert "carol-secret@example.com" not in stored_email
    assert "Carol Secret" not in stored_name
    assert stored_email.startswith("gAAAAA")  # Fernet-токен
    assert "@" not in email_index           # слепой индекс, а не сам адрес


def test_message_body_encrypted_at_rest(client, make_user):
    _, headers = make_user("dave")
    secret = "Ставлю на то, что Спартак выиграет 3:0"
    r = client.post(
        "/api/messages",
        headers=headers,
        json={
            "kind": "wall",
            "body": secret,
            "deliver_at": "2090-01-01T00:00:00Z",
        },
    )
    assert r.status_code == 201

    conn = sqlite3.connect(_db_path())
    stored = conn.execute("SELECT body_encrypted FROM messages").fetchone()[0]
    conn.close()
    assert secret not in stored


def test_password_change_revokes_old_tokens(client, make_user):
    payload, headers = make_user("erin")
    r = client.post(
        "/api/auth/me/password",
        headers=headers,
        json={"current_password": payload["password"], "new_password": "new-password-456"},
    )
    assert r.status_code == 200
    new_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.get("/api/auth/me", headers=new_headers).status_code == 200


def test_invisible_profile_is_not_found(client, make_user):
    _, hidden = make_user("ghost")
    _, viewer = make_user("watcher")

    client.patch("/api/auth/me/privacy", headers=hidden, json={"visibility": "invisible"})

    assert client.get("/api/users/ghost", headers=viewer).status_code == 404
    assert client.get("/api/users/ghost").status_code == 404
    # Сам владелец свой профиль видит.
    assert client.get("/api/users/ghost", headers=hidden).status_code == 200
    # И в поиске его нет.
    found = client.get("/api/users/search", params={"q": "ghost"}, headers=viewer).json()
    assert found == []


def test_contacts_only_visibility(client, make_user):
    _, owner = make_user("closed")
    _, stranger = make_user("stranger")
    client.patch("/api/auth/me/privacy", headers=owner, json={"visibility": "contacts"})

    assert client.get("/api/users/closed", headers=stranger).status_code == 403

    # Появилась переписка — профиль открылся.
    client.post(
        "/api/messages",
        headers=owner,
        json={"kind": "direct", "recipient_handle": "stranger", "body": "hi",
              "deliver_at": "2090-01-01T00:00:00Z"},
    )
    assert client.get("/api/users/closed", headers=stranger).status_code == 200


def test_email_search_respects_setting(client, make_user):
    make_user("findme", email="findme@example.com")
    _, seeker = make_user("seeker")

    found = client.get("/api/users/search", params={"q": "findme@example.com"}, headers=seeker)
    assert [u["handle"] for u in found.json()] == ["findme"]

    _, owner = make_user("hidden_mail", email="hidden@example.com")
    client.patch("/api/auth/me/privacy", headers=owner, json={"searchable_by_email": False})
    r = client.get("/api/users/search", params={"q": "hidden@example.com"}, headers=seeker)
    assert r.json() == []


def test_stranger_messages_can_be_blocked(client, make_user):
    _, target = make_user("wall_up")
    _, sender = make_user("outsider")
    client.patch(
        "/api/auth/me/privacy", headers=target, json={"allow_messages_from_strangers": False}
    )
    r = client.post(
        "/api/messages",
        headers=sender,
        json={"kind": "direct", "recipient_handle": "wall_up", "body": "hello",
              "deliver_at": "2090-01-01T00:00:00Z"},
    )
    assert r.status_code == 403


def test_auth_required(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/messages/inbox").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
