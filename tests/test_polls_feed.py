"""Тесты голосований-предсказаний и ленты рекомендаций."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone


def in_future(seconds: int = 3600) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()


def make_due(public_id: str) -> None:
    from sqlalchemy import select

    from app.db import session_scope
    from app.models import Message

    with session_scope() as db:
        msg = db.scalar(select(Message).where(Message.public_id == public_id))
        msg.deliver_at = datetime.now(timezone.utc) - timedelta(seconds=1)


def create_published_poll(client, headers, question="Кто победит в финале?", options=None):
    """Капсула с голосованием, немедленно опубликованная на стене."""
    options = options or ["Спартак", "Зенит", "Ничья"]
    r = client.post(
        "/api/messages",
        headers=headers,
        json={
            "kind": "wall",
            "topic": "спорт",
            "body": "Мой прогноз на финал",
            "deliver_at": in_future(),
            "poll": {"question": question, "options": options, "closes_at": in_future(86400)},
        },
    )
    assert r.status_code == 201, r.text
    make_due(r.json()["public_id"])
    client.post("/api/admin/run-scheduler")
    feed = client.get("/api/feed").json()
    return feed["items"][0]["post"]["poll"]


def test_poll_lifecycle_vote_and_resolve(client, make_user):
    _, author = make_user("oracle")
    _, voter1 = make_user("voter1")
    _, voter2 = make_user("voter2")

    poll = create_published_poll(client, author)
    assert poll["status"] == "open"
    assert len(poll["options"]) == 3
    assert poll["total_votes"] == 0

    opt_spartak = poll["options"][0]["id"]
    opt_zenit = poll["options"][1]["id"]

    r1 = client.post(f"/api/polls/{poll['public_id']}/vote",
                     headers=voter1, json={"option_id": opt_spartak})
    assert r1.status_code == 200
    r2 = client.post(f"/api/polls/{poll['public_id']}/vote",
                     headers=voter2, json={"option_id": opt_zenit})
    assert r2.json()["total_votes"] == 2

    # Доли считаются корректно.
    options = {o["id"]: o for o in r2.json()["options"]}
    assert options[opt_spartak]["votes"] == 1
    assert abs(options[opt_spartak]["share"] - 0.5) < 1e-6

    # Фиксируем исход — угадавший помечен.
    resolved = client.post(
        f"/api/polls/{poll['public_id']}/resolve",
        headers=author,
        json={"correct_option_id": opt_zenit},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"

    mine1 = client.get(f"/api/polls/{poll['public_id']}/my-vote", headers=voter1).json()
    mine2 = client.get(f"/api/polls/{poll['public_id']}/my-vote", headers=voter2).json()
    assert mine1["is_correct"] is False
    assert mine2["is_correct"] is True


def test_vote_can_be_changed_without_double_counting(client, make_user):
    _, author = make_user("author_v")
    _, voter = make_user("changer")
    poll = create_published_poll(client, author)
    a, b = poll["options"][0]["id"], poll["options"][1]["id"]

    client.post(f"/api/polls/{poll['public_id']}/vote", headers=voter, json={"option_id": a})
    r = client.post(f"/api/polls/{poll['public_id']}/vote", headers=voter, json={"option_id": b})

    data = r.json()
    assert data["total_votes"] == 1
    options = {o["id"]: o["votes"] for o in data["options"]}
    assert options[a] == 0
    assert options[b] == 1


def test_only_author_resolves_poll(client, make_user):
    _, author = make_user("owner_p")
    _, stranger = make_user("intruder")
    poll = create_published_poll(client, author)
    r = client.post(
        f"/api/polls/{poll['public_id']}/resolve",
        headers=stranger,
        json={"correct_option_id": poll["options"][0]["id"]},
    )
    assert r.status_code == 403


def test_vote_rejected_after_close(client, make_user):
    _, author = make_user("closer")
    _, voter = make_user("late_voter")
    poll = create_published_poll(client, author)

    from sqlalchemy import select

    from app.db import session_scope
    from app.models import Poll

    with session_scope() as db:
        row = db.scalar(select(Poll).where(Poll.public_id == poll["public_id"]))
        row.closes_at = datetime.now(timezone.utc) - timedelta(minutes=1)

    r = client.post(
        f"/api/polls/{poll['public_id']}/vote",
        headers=voter,
        json={"option_id": poll["options"][0]["id"]},
    )
    assert r.status_code == 409

    # Планировщик переводит просроченные голосования в locked.
    stats = client.post("/api/admin/run-scheduler").json()
    assert stats["polls_closed"] >= 0
    assert client.get(f"/api/polls/{poll['public_id']}").json()["status"] == "locked"


def test_poll_requires_two_options(client, make_user):
    _, author = make_user("bad_poll")
    r = client.post(
        "/api/messages",
        headers=author,
        json={
            "kind": "wall",
            "body": "плохой опрос",
            "deliver_at": in_future(),
            "poll": {"question": "Ну?", "options": ["Только один"]},
        },
    )
    assert r.status_code == 422


def test_anonymous_post_hides_author(client, make_user):
    _, author = make_user("shy_author")
    r = client.post(
        "/api/wall",
        headers=author,
        json={"body": "Аноним на стене", "is_anonymous": True},
    )
    assert r.status_code == 201
    assert r.json()["author"]["is_anonymous"] is True
    assert r.json()["author"]["handle"] == "anonymous"

    feed = client.get("/api/feed").json()
    assert feed["items"][0]["post"]["author"]["handle"] == "anonymous"


def test_invisible_author_post_excluded_from_feed(client, make_user):
    _, ghost = make_user("ghost_poster")
    client.post("/api/wall", headers=ghost, json={"body": "видно?"})
    client.patch("/api/auth/me/privacy", headers=ghost, json={"visibility": "invisible"})

    assert client.get("/api/feed").json()["total"] == 0

    # Но анонимный пост остаётся — авторство и так скрыто.
    client.post("/api/wall", headers=ghost, json={"body": "аноним", "is_anonymous": True})
    assert client.get("/api/feed").json()["total"] == 1


def test_feed_ranks_open_polls_and_old_capsules_higher(client, make_user):
    _, author = make_user("ranker")
    # Обычный свежий пост.
    client.post("/api/wall", headers=author, json={"body": "просто заметка"})
    # Пост с открытым голосованием.
    poll_post = client.post(
        "/api/wall",
        headers=author,
        json={
            "body": "Угадайте исход",
            "poll": {"question": "Что будет?", "options": ["А", "Б"]},
        },
    ).json()

    feed = client.get("/api/feed").json()
    assert feed["total"] == 2
    top = feed["items"][0]
    assert top["post"]["public_id"] == poll_post["public_id"]
    assert any("предсказание" in reason.lower() for reason in top["reasons"])
    assert feed["items"][0]["score"] > feed["items"][1]["score"]


def test_feed_reasons_and_topic_affinity(client, make_user):
    _, author = make_user("topic_author")
    _, reader = make_user("topic_reader")

    sport = client.post(
        "/api/wall", headers=author, json={"body": "матч", "topic": "спорт"}
    ).json()
    client.post("/api/wall", headers=author, json={"body": "стихи", "topic": "поэзия"})

    # Читатель лайкает спортивный пост — формируется интерес к теме.
    client.post(f"/api/posts/{sport['public_id']}/like", headers=reader)

    feed = client.get("/api/feed", headers=reader).json()
    reasons = [r for item in feed["items"] for r in item["reasons"]]
    assert any("спорт" in r for r in reasons)


def test_likes_and_views_counted(client, make_user):
    _, author = make_user("counter_a")
    _, viewer = make_user("counter_v")
    post = client.post("/api/wall", headers=author, json={"body": "смотрите"}).json()
    pid = post["public_id"]

    client.get(f"/api/posts/{pid}", headers=viewer)
    liked = client.post(f"/api/posts/{pid}/like", headers=viewer).json()

    assert liked["views"] >= 1
    assert liked["likes"] == 1

    # Повторный лайк тем же пользователем не накручивает счётчик интересов.
    client.post(f"/api/posts/{pid}/like", headers=viewer)
    from sqlalchemy import func, select

    from app.db import session_scope
    from app.models import Interaction

    with session_scope() as db:
        count = db.scalar(
            select(func.count()).select_from(Interaction).where(Interaction.kind == "like")
        )
    assert count == 1


def test_wall_respects_privacy(client, make_user):
    _, owner = make_user("wall_owner")
    _, stranger = make_user("wall_stranger")
    client.post("/api/wall", headers=owner, json={"body": "моя стена"})

    assert len(client.get("/api/wall/wall_owner", headers=stranger).json()) == 1

    client.patch("/api/auth/me/privacy", headers=owner, json={"visibility": "invisible"})
    assert client.get("/api/wall/wall_owner", headers=stranger).status_code == 404
    assert len(client.get("/api/wall/wall_owner", headers=owner).json()) == 1


def test_health_endpoint(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
