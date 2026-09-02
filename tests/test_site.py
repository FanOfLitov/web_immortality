"""Витрины, главная, комментарии, блог, контакты и аккаунты."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from app.config import settings


def _make(client, headers=None, **overrides) -> dict:
    payload = {
        "title": "Капсула",
        "body": "Текст",
        "open_at": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(),
        "privacy": "public",
    }
    payload.update(overrides)
    response = client.post("/api/capsules", json=payload, headers=headers or {})
    assert response.status_code == 201, response.text
    return response.json()


def _force_due(slug: str) -> None:
    db_path = settings.database_url.replace("sqlite:///", "")
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(sep=" ")
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE capsules SET open_at = ? WHERE slug = ?", (past, slug))
        conn.commit()


def test_showcases_split_opened_and_upcoming(client):
    opened = _make(client, title="Уже вскрыта")
    _force_due(opened["slug"])
    client.post("/api/admin/run-scheduler")
    _make(client, title="Ещё ждёт")

    opened_list = client.get("/api/capsules", params={"state": "opened"}).json()
    upcoming_list = client.get("/api/capsules", params={"state": "upcoming"}).json()

    assert [i["title"] for i in opened_list["items"]] == ["Уже вскрыта"]
    assert [i["title"] for i in upcoming_list["items"]] == ["Ещё ждёт"]
    assert upcoming_list["items"][0]["body"] is None


def test_home_returns_stats_and_timeline(client):
    _make(client)
    _make(client)
    opened = _make(client)
    _force_due(opened["slug"])
    client.post("/api/admin/run-scheduler")

    home = client.get("/api/home").json()
    assert home["stats"]["total"] == 3
    assert home["stats"]["opened"] == 1
    assert home["stats"]["sealed"] == 2
    assert sum(day["count"] for day in home["timeline"]) == 2
    assert len(home["recent"]) == 1


def test_category_filter(client):
    _make(client, title="Спорт", category="sports")
    _make(client, title="Технологии", category="technology")

    result = client.get(
        "/api/capsules", params={"state": "upcoming", "category": "sports"}
    ).json()
    assert [i["title"] for i in result["items"]] == ["Спорт"]


def test_invalid_category_rejected(client):
    response = client.post(
        "/api/capsules",
        json={
            "title": "X",
            "body": "Y",
            "open_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "category": "не-существует",
        },
    )
    assert response.status_code == 422


def test_comments_only_after_opening(client):
    created = _make(client)
    slug = created["slug"]

    early = client.post(
        f"/api/capsules/{slug}/comments", json={"author_name": "Гость", "body": "Жду!"}
    )
    assert early.status_code == 409

    _force_due(slug)
    client.post("/api/admin/run-scheduler")

    ok = client.post(
        f"/api/capsules/{slug}/comments", json={"author_name": "Гость", "body": "Сбылось!"}
    )
    assert ok.status_code == 201
    comments = client.get(f"/api/capsules/{slug}/comments").json()
    assert comments[0]["body"] == "Сбылось!"


def test_my_capsules_requires_auth(client, make_user):
    assert client.get("/api/capsules/mine").status_code == 401

    user = make_user()
    _make(client, headers=user["headers"], title="Моя")
    _make(client, title="Чужая")

    mine = client.get("/api/capsules/mine", headers=user["headers"]).json()
    assert [i["title"] for i in mine["items"]] == ["Моя"]


def test_register_and_login(client):
    registered = client.post(
        "/api/auth/register",
        json={
            "handle": "chronos",
            "email": "chronos@example.com",
            "password": "very-strong-pass",
            "display_name": "Хронос",
        },
    )
    assert registered.status_code == 201
    assert registered.json()["user"]["handle"] == "chronos"

    duplicate = client.post(
        "/api/auth/register",
        json={"handle": "chronos", "email": "other@example.com", "password": "very-strong-pass"},
    )
    assert duplicate.status_code == 409

    ok = client.post("/api/auth/login", json={"login": "chronos", "password": "very-strong-pass"})
    assert ok.status_code == 200

    bad = client.post("/api/auth/login", json={"login": "chronos", "password": "wrong-pass"})
    assert bad.status_code == 401


def test_contact_form_requires_correct_captcha(client):
    captcha = client.get("/api/captcha").json()
    assert "?" in captcha["question"]

    wrong = client.post(
        "/api/contact",
        json={
            "name": "Иван",
            "email": "ivan@example.com",
            "subject": "Вопрос",
            "body": "Как дела?",
            "captcha_id": captcha["captcha_id"],
            "captcha_answer": 9999,
        },
    )
    assert wrong.status_code == 400

    answer = _solve(captcha["question"])
    right = client.post(
        "/api/contact",
        json={
            "name": "Иван",
            "email": "ivan@example.com",
            "subject": "Вопрос",
            "body": "Как дела?",
            "captcha_id": captcha["captcha_id"],
            "captcha_answer": answer,
        },
    )
    assert right.status_code == 201


def test_health_reports_counters(client):
    _make(client)
    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["counters"]["total"] == 1


def test_spa_routes_served(client):
    assert client.get("/").status_code == 200
    assert client.get("/create").status_code == 200
    assert client.get("/c/anything").status_code == 200


def test_index_is_rendered_with_brand(client):
    """Название сайта подставляет бэкенд — в HTML не должно остаться плейсхолдеров."""
    from app.config import settings

    response = client.get("/")
    assert response.status_code == 200
    html = response.text
    import re

    assert not re.search(r"\{\{\w+\}\}", html), "в HTML остались неподставленные плейсхолдеры"
    assert f"<title>{settings.brand_name} — " in html
    assert f'data-brand="{settings.brand_name}"' in html
    assert "/static/app.js?v=" in html  # версионирование статики против кэша браузера
    assert response.headers["cache-control"] == "no-cache"
    # Остальные SPA-роуты отдают тот же отрендеренный шаблон.
    assert not re.search(r"\{\{\w+\}\}", client.get("/faq").text)


def test_brand_follows_settings(client):
    """IMMORTALITY_BRAND / IMMORTALITY_APP_NAME перебивают название без правки index.html."""
    from app.config import settings

    original_app, original_brand = settings.app_name, settings.brand
    try:
        settings.brand = "Test Brand"
        assert settings.brand_name == "Test Brand"
        html = client.get("/").text
        assert "Test Brand" in html
        assert "Immortality" not in html
        # Название в Swagger (title приложения) фиксируется при импорте, а index.html
        # рендерится на каждый запрос — поэтому переименование видно сразу, без танцев.
        assert client.get("/openapi.json").json()["info"]["title"]
    finally:
        settings.app_name = original_app
        settings.brand = original_brand


def test_assets_have_no_unrendered_placeholders(client):
    """/static/* не проходит через рендерер, поэтому плейсхолдеров там быть не должно."""
    import re
    from app.main import STATIC_DIR

    for name in ("app.js", "styles.css"):
        text = (STATIC_DIR / name).read_text(encoding="utf-8")
        assert not re.search(r"\{\{\w+\}\}", text), f"плейсхолдер не подставлен в {name}"
        served = client.get(f"/static/{name}")
        assert served.status_code == 200
    # Словари i18n намеренно содержат {{BRAND}} — их подставляет t()/withBrand().
    i18n = (STATIC_DIR / "i18n.js").read_text(encoding="utf-8")
    assert i18n.count("{{BRAND}}") == 2
    assert "Immortality" in i18n  # запасное значение, если страница отдана минуя рендерер


def _solve(question: str) -> int:
    digits = [int(x) for x in question.replace("?", "").split() if x.isdigit()]
    return digits[0] + digits[1] if "+" in question else digits[0] - digits[1]
