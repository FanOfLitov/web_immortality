"""Наполняет базу демо-данными: пользователи, посты из прошлого, предсказания.

Запуск:  python seed_demo.py  (сервер при этом может быть запущен)
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.crypto import blind_index, hash_password, random_token
from app.db import init_db, session_scope
from app.models import (
    DeliveryStatus,
    Message,
    MessageKind,
    Poll,
    PollOption,
    PollStatus,
    Post,
    User,
    Visibility,
    Vote,
)

PASSWORD = "demo-pass-123"

PEOPLE = [
    ("anna", "anna@example.com", "Анна Петрова", Visibility.PUBLIC, False),
    ("maks", "maks@example.com", "Максим Орлов", Visibility.PUBLIC, False),
    ("lera", "lera@example.com", "Валерия Ким", Visibility.PUBLIC, True),
    ("ghost", "ghost@example.com", "Тень", Visibility.INVISIBLE, True),
    ("igor", "igor@example.com", "Игорь Соколов", Visibility.CONTACTS, False),
]

# (текст, тема, дней назад написано, дней назад раскрыто, анонимно)
POSTS = [
    ("Поставил 5000 на то, что наши выйдут в финал. Если читаешь это — значит, всё уже решилось. "
     "Надеюсь, я не зря продал велосипед.", "спорт", 420, 1, False),
    ("Пишу себе в будущее: если через год я всё ещё работаю в этом офисе — уволься немедленно. "
     "Ты сам знаешь, что прав.", "карьера", 380, 0, False),
    ("Сегодня купил биткоин по цене чашки кофе. Через 10 лет посмеёмся вместе.", "финансы", 3650, 2, False),
    ("Я так и не сказал ей, что чувствую. Пусть эта капсула откроется, когда станет не страшно.",
     "любовь", 200, 0, True),
    ("Прогноз: через год я пробегу марафон. Сейчас не могу подняться на пятый этаж без одышки.",
     "спорт", 366, 1, False),
    ("Мама сказала: «Всё наладится». Оставляю это себе на чёрный день.", "жизнь", 900, 3, False),
    ("Ставка дня: команда-аутсайдер возьмёт кубок. Коэффициент 12.5, ставлю зарплату.",
     "спорт", 500, 0, True),
]

POLLS = [
    ("Кто выиграет финал чемпионата?", ["Спартак", "Зенит", "ЦСКА", "Ничья"], "спорт", 5, None),
    ("Будет ли биткоин дороже 200 тысяч долларов к концу года?", ["Да", "Нет"], "финансы", 12, None),
    ("Полечу ли я в отпуск в этом году?", ["Полечу", "Останусь дома"], "жизнь", -3, 0),
    ("Сдам ли я экзамен с первого раза?", ["Сдам", "Провалю"], "учёба", -10, 0),
]


def now() -> datetime:
    return datetime.now(timezone.utc)


def seed() -> None:
    init_db()
    random.seed(42)

    with session_scope() as db:
        if db.scalar(select(User).where(User.handle == "anna")):
            print("Демо-данные уже есть. Удалите data/immortality.db для пересоздания.")
            return

        users: dict[str, User] = {}
        for handle, email, name, visibility, anon in PEOPLE:
            user = User(
                handle=handle,
                email_index=blind_index(email),
                email_encrypted=email,
                display_name_encrypted=name,
                bio_encrypted=f"Пишу письма в будущее с {now().year - 1} года.",
                password_hash=hash_password(PASSWORD),
                visibility=visibility,
                anonymous_by_default=anon,
                created_at=now() - timedelta(days=random.randint(100, 900)),
            )
            db.add(user)
            users[handle] = user
        db.flush()

        handles = list(users)

        # Раскрытые посты «из прошлого».
        created_posts: list[Post] = []
        for i, (body, topic, written_ago, published_ago, anon) in enumerate(POSTS):
            author = users[handles[i % len(handles)]]
            written = now() - timedelta(days=written_ago)
            published = now() - timedelta(days=published_ago, hours=random.randint(0, 20))
            msg = Message(
                public_id=random_token(9),
                sender_id=author.id,
                kind=MessageKind.WALL,
                body_encrypted=body,
                topic=topic,
                is_anonymous=anon,
                created_at=written,
                deliver_at=published,
                delivered_at=published,
                status=DeliveryStatus.DELIVERED,
            )
            db.add(msg)
            db.flush()
            post = Post(
                public_id=random_token(9),
                message_id=msg.id,
                author_id=author.id,
                body_encrypted=body,
                topic=topic,
                is_anonymous=anon,
                written_at=written,
                published_at=published,
                views=random.randint(5, 300),
                likes=random.randint(0, 40),
            )
            db.add(post)
            created_posts.append(post)
        db.flush()

        # Голосования-предсказания на части постов.
        for i, (question, options, topic, closes_in_days, resolved_index) in enumerate(POLLS):
            post = created_posts[i]
            poll = Poll(
                public_id=random_token(9),
                author_id=post.author_id,
                post_id=post.id,
                question_encrypted=question,
                topic=topic,
                is_anonymous=post.is_anonymous,
                created_at=post.published_at,
                closes_at=now() + timedelta(days=closes_in_days),
                status=PollStatus.OPEN if closes_in_days > 0 else PollStatus.LOCKED,
            )
            db.add(poll)
            db.flush()

            option_rows = []
            for position, text in enumerate(options):
                row = PollOption(poll_id=poll.id, position=position, text_encrypted=text)
                db.add(row)
                option_rows.append(row)
            db.flush()

            # Голоса от разных пользователей.
            voters = random.sample(handles, k=min(len(handles), random.randint(2, 4)))
            for handle in voters:
                choice = random.choice(option_rows)
                db.add(Vote(poll_id=poll.id, option_id=choice.id, user_id=users[handle].id))
                choice.votes += 1
                poll.total_votes += 1

            if resolved_index is not None:
                correct = option_rows[resolved_index]
                poll.status = PollStatus.RESOLVED
                poll.correct_option_id = correct.id
                poll.resolves_at = now() - timedelta(days=1)
                for vote in db.scalars(select(Vote).where(Vote.poll_id == poll.id)):
                    vote.is_correct = vote.option_id == correct.id

        # Запечатанные капсулы, которые раскроются в ближайшие минуты — видно, как работает планировщик.
        db.add(
            Message(
                public_id=random_token(9),
                sender_id=users["anna"].id,
                kind=MessageKind.WALL,
                body_encrypted="Эта капсула раскрылась прямо у вас на глазах — привет из недавнего прошлого!",
                topic="жизнь",
                created_at=now() - timedelta(days=30),
                deliver_at=now() + timedelta(seconds=90),
                status=DeliveryStatus.SCHEDULED,
            )
        )
        db.add(
            Message(
                public_id=random_token(9),
                sender_id=users["maks"].id,
                kind=MessageKind.DIRECT,
                recipient_user_id=users["anna"].id,
                subject_encrypted="Через год",
                body_encrypted="Аня, если ты это читаешь — значит, год прошёл. Как оно там?",
                created_at=now(),
                deliver_at=now() + timedelta(days=365),
                status=DeliveryStatus.SCHEDULED,
            )
        )

    print("Демо-данные созданы.")
    print(f"Пользователи: {', '.join(h for h, *_ in PEOPLE)} — пароль у всех: {PASSWORD}")


if __name__ == "__main__":
    seed()
