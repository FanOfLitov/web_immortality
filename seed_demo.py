"""Наполнение базы демо-данными: блог, публичные капсулы, наблюдатели, комментарии.

Запуск:  .venv/bin/python seed_demo.py [--reset]
"""
from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from app.crypto import blind_index, capsule_slug
from app.db import init_db, session_scope
from app.models import (
    BlogPost,
    Capsule,
    CapsuleStatus,
    Comment,
    Observer,
    Privacy,
)

NOW = datetime.now(timezone.utc)
random.seed(20140901)


BLOG_POSTS = [
    (
        "why-people-write-to-the-future",
        "Зачем люди пишут письма в будущее",
        "Тысячи лет назад послания замуровывали в фундаменты храмов. Сегодня их шифруют и ставят на таймер.",
        "[b]Первая капсула времени[/b] в современном понимании была заложена в 1938 году на Всемирной "
        "выставке в Нью-Йорке — её условились вскрыть через пять тысяч лет.\n\n"
        "Мотивы с тех пор не изменились. Человек хочет убедиться, что его сегодняшние мысли имеют вес; "
        "хочет проверить себя — сбудется ли прогноз; хочет поговорить с тем, кем станет через десять лет.\n\n"
        "Цифровая капсула добавляет к этому то, чего не было у бетонного ящика: [i]точность[/i]. "
        "Письмо придёт ровно в назначенную минуту, а не когда о нём вспомнят потомки.",
    ),
    (
        "how-accurate-are-predictions",
        "Насколько точны предсказания пользователей",
        "Мы посмотрели на вскрытые капсулы с прогнозами и посчитали, как часто авторы оказываются правы.",
        "Краткосрочные прогнозы на один-два года сбываются примерно в [b]67 %[/b] случаев. "
        "Стоит растянуть горизонт до пяти лет и больше — и точность падает до [b]34 %[/b].\n\n"
        "По темам картина ещё интереснее:\n"
        "Спорт — 78 %. Технологии — 65 %. Личные цели — 52 %. Экономика — 41 %.\n\n"
        "Вывод простой: человек неплохо предсказывает то, где правила известны и число исходов ограничено, "
        "и почти не предсказывает то, что зависит от решений миллионов других людей.",
    ),
    (
        "letters-to-children",
        "Письма детям, которые прочитают их взрослыми",
        "Самая частая приватная капсула — не предсказание, а обращение родителя к ребёнку.",
        "Такие капсулы почти всегда приватные: ссылку отдают лично, иногда записывают на бумаге и кладут "
        "в конверт «вскрыть на восемнадцатилетие».\n\n"
        "Несколько наблюдений от тех, кто уже так сделал:\n"
        "[b]Пишите конкретно.[/b] Через пятнадцать лет ценность имеет деталь, а не абстрактное напутствие.\n"
        "[b]Добавьте дату и контекст.[/b] Сколько стоил хлеб, о чём спорили в новостях, какая была погода.\n"
        "[b]Не пугайтесь пафоса.[/b] Читателю будет не смешно — ему будет важно.",
    ),
    (
        "how-we-encrypt-capsules",
        "Как устроено шифрование капсул",
        "Что именно лежит у нас в базе, пока капсула ждёт своей даты, и почему мы не можем её прочитать раньше.",
        "Заголовок, текст, имя автора и адреса почты хранятся зашифрованными: [b]Fernet[/b] поверх ключа, "
        "выведенного функцией HKDF из мастер-секрета сервера.\n\n"
        "Поиск по e-mail работает через [i]слепой индекс[/i] — HMAC-SHA256 от нормализованного адреса. "
        "Это позволяет находить дубликаты наблюдателей, не храня сам адрес в открытом виде.\n\n"
        "Пока капсула запечатана, API физически не отдаёт поле с текстом: оно вырезается на уровне сериализации, "
        "а не прячется в интерфейсе. Пароли аккаунтов хешируются Argon2id.",
    ),
    (
        "one-hour-capsules",
        "Капсулы на один час: неожиданный сценарий",
        "Мы думали, что минимальный срок в час никому не нужен. Оказалось, это один из самых популярных пресетов.",
        "Люди используют часовые капсулы как способ зафиксировать решение до того, как узнают результат: "
        "ставка на матч, ответ на собеседовании, догадка о результате голосования.\n\n"
        "Это честная форма спора с самим собой: текст запечатан, изменить его нельзя, и через час "
        "видно, что именно ты думал до того, как всё стало очевидным.",
    ),
    (
        "public-timeline",
        "Что происходит с публичной капсулой после вскрытия",
        "Короткая заметка о том, как капсула попадает в общую ленту и почему это работает именно так.",
        "До даты вскрытия публичная капсула видна в календаре ближайших открытий — но только как "
        "счётчик на нужном дне. Ни заголовка, ни текста.\n\n"
        "В момент вскрытия планировщик меняет статус, рассылает письма автору и всем наблюдателям, "
        "и капсула появляется в разделе «Открытые». С этого момента её можно комментировать.\n\n"
        "Приватные капсулы через эту процедуру не проходят: письма уходят, но в ленту капсула не попадает никогда.",
    ),
]


OPENED_CAPSULES = [
    (
        "Кто выиграет чемпионат 2024 года",
        "sports",
        "Мой прогноз: финал возьмут в трёх партиях, а MVP станет игрок, которого сейчас держат на скамейке.\n\n"
        "Пишу это в баре после четвертьфинала, все вокруг уверены в фаворите. [b]Я — нет.[/b]",
        "Игорь",
        18,
        41,
    ),
    (
        "Через год у меня будет свой проект",
        "personal",
        "Цель: к этой дате уйти с найма и жить на доход от собственного продукта.\n\n"
        "Что я сделаю: каждый вечер два часа на разработку, каждую субботу — разговор с потенциальным клиентом.\n"
        "Как пойму, что достиг: тридцать платящих пользователей.",
        "Аноним",
        6,
        88,
    ),
    (
        "Prediction: AI assistants in every browser",
        "technology",
        "By the time this opens, writing code without an assistant will feel like writing email without spellcheck.\n\n"
        "I am typing this on a laptop that overheats when I open twelve tabs. Let us see how that ages.",
        "Marta",
        27,
        63,
    ),
    (
        "Письмо себе на тридцатилетие",
        "personal",
        "Привет. Если ты это читаешь, значит, всё получилось хотя бы наполовину.\n\n"
        "Помни, что в этот момент ты боялся сменить работу, боялся переезда и боялся сказать вслух, "
        "чего на самом деле хочешь. [i]Интересно, чего ты боишься сейчас.[/i]",
        "Аноним",
        3,
        120,
    ),
    (
        "Экономический прогноз на конец года",
        "economy",
        "Прогноз: ключевая ставка окажется выше, чем ждёт консенсус, а рынок жилья замрёт до весны.\n\n"
        "Сегодня все уверены в обратном. Проверим.",
        "Дмитрий",
        11,
        35,
    ),
    (
        "A note to whoever finds this",
        "society",
        "I am writing this on an ordinary Tuesday. Nothing historic happened today, and that is exactly the point.\n\n"
        "Ordinary days are what the future forgets first. Bread cost a little too much, the bus was late, "
        "and the news argued about something that will sound absurd to you.",
        "Anonymous",
        44,
        17,
    ),
    (
        "Наша команда доживёт до релиза",
        "technology",
        "Мы начали три месяца назад вчетвером. К моменту вскрытия капсулы либо будет релиз, либо не будет нас.\n\n"
        "Ставлю на релиз.",
        "Команда Skyline",
        9,
        52,
    ),
    (
        "Семейный рецепт, который нельзя потерять",
        "family",
        "Бабушка диктовала по телефону, я записывал в спешке. Кладу сюда, чтобы через год не искать по блокнотам.\n\n"
        "Тесто, начинка, полтора часа при ста восьмидесяти. Остальное — на глаз, как она и говорила.",
        "Аноним",
        2,
        9,
    ),
]


UPCOMING_CAPSULES = [
    ("Прогноз на следующий сезон", "sports", "Запечатано до конца сезона.", "Игорь", timedelta(hours=6), 4, False),
    ("Will remote work survive?", "society", "A prediction about offices.", "Marta", timedelta(days=1, hours=3), 12, True),
    ("Мой план на год", "personal", "Личные цели по SMART.", "Аноним", timedelta(days=2), 1, False),
    ("Курс через двенадцать месяцев", "economy", "Ставлю цифру и жду.", "Дмитрий", timedelta(days=4, hours=8), 23, True),
    ("技術 forecast 2031", "technology", "Long-horizon prediction.", "Anonymous", timedelta(days=6), 7, False),
    ("Письмо дочери на выпускной", "family", "Приватное письмо.", "Аноним", timedelta(days=9), 0, False),
    ("Что станет с городом", "society", "Прогноз о районе, где я вырос.", "Пётр", timedelta(days=14), 31, False),
    ("Ten-year fitness bet", "personal", "A bet with my brother.", "Alex", timedelta(days=21), 55, True),
    ("Итоги десятилетия", "predictions", "Пять предсказаний сразу.", "Аноним", timedelta(days=40), 104, True),
    ("Капсула на сто лет", "other", "Для тех, кто будет после нас.", "Аноним", timedelta(days=95), 8, False),
    ("Прогноз погоды на завтра", "other", "Шуточная капсула.", "Аноним", timedelta(hours=20), 0, False),
    ("Startup post-mortem", "technology", "Sealed until the anniversary.", "Anonymous", timedelta(days=3), 5, False),
]


COMMENTS = [
    ("Сергей", "Не угадал, но рассуждение красивое."),
    ("Аноним", "Наткнулся случайно и залип на полчаса."),
    ("Marta", "This aged surprisingly well."),
    ("Ольга", "Спасибо, что оставили это здесь."),
    ("Иван", "Через год перечитаю снова."),
]


def wipe(db) -> None:
    db.execute(delete(Comment))
    db.execute(delete(Observer))
    db.execute(delete(Capsule))
    db.execute(delete(BlogPost))


def seed_blog(db) -> int:
    created = 0
    for i, (slug, title, excerpt, body) in enumerate(BLOG_POSTS):
        if db.scalar(select(BlogPost).where(BlogPost.slug == slug)):
            continue
        db.add(
            BlogPost(
                slug=slug,
                title=title,
                excerpt=excerpt,
                body=body,
                published_at=NOW - timedelta(days=6 * i + 2),
            )
        )
        created += 1
    return created


def add_observers(db, capsule: Capsule, count: int) -> None:
    for i in range(count):
        email = f"observer{i}.{capsule.slug[:6]}@example.com"
        db.add(
            Observer(
                capsule_id=capsule.id,
                email_index=blind_index(email),
                email_encrypted=email,
                notified_at=NOW if capsule.status is CapsuleStatus.OPENED else None,
            )
        )
    capsule.observer_count = count


def seed_capsules(db) -> tuple[int, int]:
    opened = 0
    for i, (title, category, body, owner, observers, days_ago) in enumerate(OPENED_CAPSULES):
        open_at = NOW - timedelta(days=days_ago, hours=random.randint(0, 20))
        capsule = Capsule(
            slug=capsule_slug(),
            title=title,
            body=body,
            owner_name=owner,
            category=category,
            privacy=Privacy.PUBLIC,
            status=CapsuleStatus.OPENED,
            sealed_at=open_at - timedelta(days=random.randint(30, 400)),
            open_at=open_at,
            opened_at=open_at,
            is_featured=i < 2,
            views=random.randint(40, 900),
        )
        db.add(capsule)
        db.flush()
        add_observers(db, capsule, observers)

        for author, text in random.sample(COMMENTS, random.randint(0, 3)):
            db.add(
                Comment(
                    capsule_id=capsule.id,
                    author_name=author,
                    body=text,
                    created_at=open_at + timedelta(hours=random.randint(1, 200)),
                )
            )
        opened += 1

    sealed = 0
    for title, category, body, owner, delta, observers, featured in UPCOMING_CAPSULES:
        private = "дочери" in title
        capsule = Capsule(
            slug=capsule_slug(),
            title=title,
            body=body,
            owner_name=owner,
            category=category,
            privacy=Privacy.PRIVATE if private else Privacy.PUBLIC,
            status=CapsuleStatus.SEALED,
            sealed_at=NOW - timedelta(days=random.randint(1, 60)),
            open_at=NOW + delta,
            is_featured=featured,
            views=random.randint(5, 200),
        )
        db.add(capsule)
        db.flush()
        add_observers(db, capsule, observers)
        sealed += 1

    return opened, sealed


def main() -> None:
    reset = "--reset" in sys.argv
    init_db()
    with session_scope() as db:
        if reset:
            wipe(db)
        posts = seed_blog(db)
        opened, sealed = seed_capsules(db)

    print(f"Добавлено: постов блога {posts}, вскрытых капсул {opened}, запечатанных {sealed}")


if __name__ == "__main__":
    main()
