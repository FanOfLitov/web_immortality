# Immortality (клон The Time Capsule)

Клон сервиса цифровых капсул времени [app.thetimecapsule.org](https://app.thetimecapsule.org),
написанный с нуля на Python. Пользователь пишет сообщение сегодня, выбирает дату вскрытия —
от одного часа до ста лет — и запечатывает его. До назначенной минуты текст хранится
зашифрованным и не отдаётся ни через API, ни через витрины сайта.

Регистрация не нужна: после создания капсулы автор получает уникальную ссылку `/c/<hash>`.

Интерфейс двуязычный (RU/EN), тема — изумрудные акценты на тёмном графите.

---

## Возможности

**Капсулы**
- Создание без регистрации, мастер в 4 шага: Содержание → Детали → Время и доступ → Проверка.
- Пресеты срока: 1 час, 1 день, 1 неделя, 1 месяц, 1 год, 5 лет, 10 лет (предел — 100 лет).
- Публичные и приватные. Приватные не попадают ни в одну витрину — ключ доступа это сама ссылка.
- BBCode-разметка: `[b]`, `[i]`, `[u]`, `[url=…]…[/url]`.
- Шаблоны предсказаний (Sports, Technology, Personal Goal, Economic, Social) и рамки целей (SMART, OKR, BHAG).
- Изображение к капсуле: JPG/PNG/GIF/WEBP до 5 МБ, формат определяется по сигнатуре файла, а не по имени.
- Токен управления для анонимного автора — позволяет удалить капсулу, пока она запечатана.

**Наблюдатели и социальное**
- Любой посетитель может оставить e-mail на странице капсулы и получить письмо в момент вскрытия.
- Пять рангов по числу наблюдателей: `dust` (0), `stone` (≥5), `bronze` (≥20), `silver` (≥50), `gold` (≥100).
- Комментарии — только к вскрытым капсулам.
- Счётчик просмотров.

**Витрины**
- Главная: счётчики Total / Sealed / Opened / Observers, календарная лента ближайших вскрытий
  по дням со счётчиками, недавно открытые, избранные, свежие посты блога.
- Разделы «Открытые» и «Ожидают» с фильтром по категориям и постраничной подгрузкой.
- Таймер обратного отсчёта в реальном времени на карточках и на странице капсулы.

**Контент-страницы**
- Блог: список и просмотр записи.
- FAQ (аккордеон), About со статистикой точности предсказаний.
- Обратная связь: арифметическая капча + honeypot-поле против ботов.

---

## Стек

| Слой | Технология |
|---|---|
| API | FastAPI, Pydantic v2 |
| БД | SQLAlchemy 2 + SQLite (WAL) |
| Шифрование | `cryptography` (Fernet), HKDF, Argon2id, PyJWT |
| Планировщик | asyncio-цикл внутри приложения |
| Фронтенд | ванильный JS (SPA без сборки), CSS без фреймворков |
| Тесты | pytest + httpx TestClient |

---

## Получение кода

⚠️ Ветка `main` в репозитории содержит только `README.md`. Весь код клона лежит
в ветке `arena/01a02e85-web-immortality`:

```bash
git clone https://github.com/FanOfLitov/web_immortality.git
cd web_immortality
git checkout arena/01a02e85-web-immortality
git pull
```

Если проект уже склонирован и в `app/` видны файлы `database.py`, `models/user.py`,
`routers/polls.py` — это старый код мессенджера, а не этот клон. Обновитесь командой выше
(или `git fetch origin && git reset --hard origin/arena/01a02e85-web-immortality`).

## Запуск

Самый простой вариант — один скрипт, он же работает и на Windows, и на Linux/macOS:

```bash
python run.py                 # сам создаст .venv, поставит пакеты, нальёт демо-данные
```

Полезные флаги: `--port 8080`, `--dev` (autoreload + debug), `--reset-db`, `--seed`,
`--no-seed`, `--no-browser`.

### Вручную, Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

cp .env.example .env          # задайте IMMORTALITY_SECRET_KEY
.venv/bin/python seed_demo.py # необязательно: демо-капсулы и блог

.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Вручную, Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1        # либо .venv\Scripts\activate.bat для cmd.exe
python -m pip install -r requirements.txt

Copy-Item .env.example .env         # задайте IMMORTALITY_SECRET_KEY
python seed_demo.py                 # необязательно: демо-капсулы и блог

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Активировать окружение не обязательно: вместо `python` можно каждый раз писать
`.\.venv\Scripts\python.exe` (на Linux — `.venv/bin/python`). Без активации
`pip install` ставит пакеты в глобальный Python, а не в `.venv`.

Если PowerShell пишет «не удается загрузить файл ... ExecutionPolicy»:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

или запускайте интерпретатор прямым путём, минуя `Activate.ps1`.

- Сайт: <http://localhost:8000>
- Swagger: <http://localhost:8000/docs>

### Тесты

```bash
.venv/bin/python -m pytest -q      # Linux/macOS, 30 passed
.\.venv\Scripts\python.exe -m pytest -q   # Windows
```

### Частые ошибки

| Сообщение | Причина и решение |
|---|---|
| `AttributeError: 'Settings' object has no attribute 'DATABASE_URL'` | Старый код мессенджера вместо клона — в `app/` нет `config.py` с настройками этого проекта. Сделайте `git checkout arena/01a02e85-web-immortality && git pull` (см. «Получение кода»). |
| `source : Имя "source" не распознано` | `source` — команда bash. В PowerShell активируют через `.\.venv\Scripts\Activate.ps1`, а на Windows вообще достаточно `py run.py`. |
| `ModuleNotFoundError: No module named 'fastapi'` | Пакеты поставились в глобальный Python, потому что venv не был активирован. Либо активируйте его, либо запускайте `python run.py`. |
| `python3` не найден | На Windows команда называется `py` (или `python`). |

---

## Переименование сайта (бренд)

Название сервиса живёт **в одном месте** — в настройках. `static/index.html` — это шаблон:
бэкенд подставляет в него `{{BRAND}}`, `{{TAGLINE}}` и `{{VER}}` при каждой отдаче страницы.

```bash
# .env
IMMORTALITY_APP_NAME=Immortality        # <title>, шапка, подвал, About/FAQ, Swagger
# IMMORTALITY_BRAND=Immortality         # если в UI нужно имя, отличное от app_name
# IMMORTALITY_TAGLINE=запечатай будущее # подпись в <title>
```

После правки `.env` — перезапустить `python run.py`. Отдельно править `index.html`
или `static/i18n.js` не нужно: `t('brand')` в шаблоне и текст About/FAQ подхватывают
значение из настроек (`{{BRAND}}`).

Почему раньше правка `index.html` «не работала»:

1. Надписи в шапке и подвале помечены `data-i18n="brand"` — их на каждом рендере
   перезаписывает `static/i18n.js`, а `document.title` собирает `static/app.js`.
2. Браузер держит в кэше и `index.html`, и `/static/*.js`. Теперь HTML отдаётся с
   `cache-control: no-cache`, а к ссылкам на статику добавлен `?v=<хэш статики>`,
   который меняется при любой правке в `static/`. Если после перезапуска всё ещё
   видно старое название — сделайте жёсткое обновление: **Ctrl+F5** (Windows) или
   **Shift+Reload** (Firefox).

---

## Безопасность и приватность

- **Шифрование полей.** Заголовок, текст, имя автора, адреса наблюдателей и тексты комментариев
  хранятся зашифрованными типом `EncryptedText` (Fernet: AES-128-CBC + HMAC-SHA256).
  Ключ выводится из `IMMORTALITY_SECRET_KEY` через HKDF с раздельными контекстами
  (`field-encryption`, `blind-index`, `jwt-signing`, `captcha`).
  Тест проверяет, что в дампе `iterdump()` нет открытого текста капсулы.
- **Скрытие до срока.** Поле `body` вырезается на уровне сериализации, пока `status = sealed`.
  Исключение — сам автор (по cookie-сессии или токену управления).
- **Слепой индекс.** Поиск по e-mail идёт по HMAC-SHA256 от нормализованного адреса,
  поэтому дубликаты наблюдателей ловятся без хранения адреса в открытом виде.
- **Пароли** (для необязательных аккаунтов) — Argon2id, time_cost=2, 64 MiB, parallelism=2.
- Cookie `access_token`: `httponly`, `samesite=lax`, `secure` вне debug-режима.
- Заголовки `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` на каждом ответе.

---

## Как вскрываются капсулы

Фоновый планировщик (`app/services/scheduler.py`) раз в 5 секунд выбирает капсулы с
наступившим `open_at`, переводит их в статус `opened`, проставляет `opened_at` и рассылает письма:
автору — с содержимым, наблюдателям — со ссылкой без содержимого.

Если SMTP не настроен, письма складываются в `data/outbox/*.json` — удобно для локальной отладки.
Неудачные доставки повторяются до `max_delivery_attempts` (5), после чего капсула помечается `failed`.

Ручной прогон (используется в тестах и для демонстрации):

```bash
curl -X POST http://localhost:8000/api/admin/run-scheduler
```

---

## API

| Метод | Путь | Назначение |
|---|---|---|
| `POST` | `/api/capsules` | Создать капсулу (регистрация не нужна) |
| `POST` | `/api/capsules/upload` | Загрузить изображение (multipart, ≤ 5 МБ) |
| `GET` | `/api/capsules?state=opened\|upcoming\|featured` | Витрины с фильтром по категории |
| `GET` | `/api/capsules/mine` | Свои капсулы (нужен аккаунт) |
| `GET` | `/api/capsules/{slug}` | Капсула по ссылке |
| `DELETE` | `/api/capsules/{slug}` | Удалить запечатанную (владелец или `X-Manage-Token`) |
| `POST` | `/api/capsules/{slug}/observers` | Стать наблюдателем |
| `GET`/`POST` | `/api/capsules/{slug}/comments` | Комментарии вскрытой капсулы |
| `GET` | `/api/home` | Данные главной: счётчики, лента, витрины |
| `GET` | `/api/stats` | Счётчики Total / Sealed / Opened / Observers |
| `GET` | `/api/blog`, `/api/blog/{slug}` | Блог |
| `GET` | `/api/captcha` | Арифметическая капча (stateless, TTL 15 мин) |
| `POST` | `/api/contact` | Обратная связь |
| `GET` | `/api/health` | Статус приложения и планировщика |
| `POST` | `/api/auth/register`, `/login`, `/logout`, `/me` | Необязательные аккаунты |

---

## Структура

```
app/
  config.py            настройки (env-префикс IMMORTALITY_)
  crypto.py            HKDF-ключи, EncryptedText, слепой индекс, Argon2id, JWT
  db.py                engine, сессии, init_db
  models.py            Capsule, Observer, Comment, User, BlogPost, ContactMessage, ранги
  schemas.py           Pydantic-схемы и валидация даты вскрытия
  routers/             auth.py, capsules.py, site.py
  services/            capsules.py, scheduler.py, mailer.py, captcha.py, security.py
  main.py              приложение, middleware, SPA-маршруты
static/
  index.html           каркас SPA (шаблон: BRAND / TAGLINE / VER подставляет бэкенд)
  app.js               роутер, мастер создания, страницы, BBCode-рендер
  i18n.js              словари RU/EN, тексты About/FAQ, шаблоны предсказаний
  styles.css           тёмная изумрудная тема
tests/                 30 тестов: капсулы, наблюдатели, витрины, блог, капча
seed_demo.py           демо-данные: блог, вскрытые и запечатанные капсулы
run.py               универсальный запуск: venv + зависимости + uvicorn (Win/Linux/macOS)
```

---

## Ограничения по умолчанию

| Параметр | Значение |
|---|---|
| Срок вскрытия | от 60 секунд до 100 лет |
| Длина текста | 20 000 символов |
| Длина заголовка | 200 символов |
| Размер изображения | 5 МБ |
| Наблюдателей на капсулу | 50 |
| Капча | арифметическая, TTL 15 минут |

## Отличия от оригинала

Сознательно не реализованы VIP-подписка, location-капсулы и значок Dogecoin-защиты.
Флаги для них остались в модели данных, но UI и логики за ними нет.
