# TimeCapsule Messenger - Specification

## Concept & Vision

**TimeCapsule** — это мессенджер нового поколения, позволяющий отправлять сообщения в будущее, создавать голосования с предсказаниями исходов, получать рекомендации на основе "архивных" постов и сохранять приватность через шифрование профилей. Атмосфера — минималистичная, как Google: чистые линии, много воздуха, фокус на контенте.

**Ключевая метафора**: капсула времени для цифровой эпохи.

---

## Design Language

### Aesthetic Direction
Минимализм Google: белый фон, чёткая типографика, акцентные цвета только для интерактивных элементов. Никаких отвлекающих декораций.

### Color Palette
```
--bg-primary: #FFFFFF
--bg-secondary: #F8F9FA
--bg-tertiary: #E8EAED
--text-primary: #202124
--text-secondary: #5F6368
--text-muted: #9AA0A6
--accent-primary: #4285F4 (Google Blue)
--accent-success: #34A853 (Google Green)
--accent-warning: #FBBC05 (Google Yellow)
--accent-danger: #EA4335 (Google Red)
--border: #DADCE0
--shadow: rgba(60, 64, 67, 0.15)
```

### Typography
- **Font**: Google Sans, system-ui, -apple-system, sans-serif
- **Headings**: 24px/32px bold
- **Body**: 14px/20px regular
- **Small**: 12px/16px regular
- **Monospace**: Roboto Mono (для дат, кодов)

### Spatial System
- Base unit: 8px
- Padding: 16px, 24px, 32px
- Border radius: 8px (cards), 24px (buttons), 50% (avatars)
- Max content width: 640px (feed), 1200px (layout)

### Motion Philosophy
- Transitions: 200ms ease-out для hover, 300ms для появления
- Subtle scale на hover карточек (1.01)
- Smooth scroll, fade-in для новых элементов
- Loading: skeleton screens, не спиннеры

### Visual Assets
- Icons: Google Material Symbols (Outlined, weight 300)
- Avatars: инициалы на цветном фоне или загруженное изображение
- Empty states: простые иллюстрации с emoji

---

## Layout & Structure

### Page Structure
1. **Header** (fixed, 64px): Logo, search, user menu
2. **Navigation Sidebar** (240px, collapsible): основные разделы
3. **Main Content** (flexible): лента/контент
4. **Right Panel** (300px, optional): рекомендации, тренды

### Responsive Strategy
- Desktop (>1200px): Full 3-column layout
- Tablet (768-1200px): Sidebar collapsed, 2 columns
- Mobile (<768px): Single column, bottom navigation

### Page Routes
```
/                    → Dashboard (лента с капсулами)
/capsules/new        → Создание новой капсулы
/capsules/{id}       → Просмотр капсулы
/polls/new           → Создание голосования
/polls/{id}          → Просмотр голосования
/wall/{username}     → Стенка пользователя
/messages            → Личные сообщения
/messages/{chat_id}  → Чат
/profile             → Мой профиль (настройки приватности)
/profile/{username}  → Чужой профиль
/settings            → Настройки
/auth/login          → Вход
/auth/register       → Регистрация
```

---

## Features & Interactions

### 1. Delayed Messages (Time Capsules)
**Создание**:
- Выбор даты/времени раскрытия (минимум 1 минута в будущем)
- Тип: личное сообщение, пост на стену, голосование
- Опционально: прикрепление файла, опрос для раскрытия

**Раскрытие**:
- Backend job (APScheduler) проверяет готовые капсулы
- Push уведомление подписчикам
- Капсула появляется в ленте с пометкой "Из прошлого"

**Визуализация**:
- Countdown timer
- "Замороженное" состояние (размытие, иконка часов)
- Анимация "размораживания" при раскрытии

### 2. Email Notifications
**Настройки**:
- Вкл/выкл уведомления на email
- Фильтры: новые капсулы, упоминания, голосования
- Периодичность: мгновенно, ежедневно, еженедельно

**Триггеры**:
- Новое сообщение
- Капсула раскрыта
- Результат голосования
- Новый подписчик

### 3. User-to-User Messaging
**Функции**:
- Прямые сообщения между пользователями
- Групповые чаты
- Отложенные сообщения (как капсулы)
- Статусы: отправлено, доставлено, прочитано
- Шифрование end-to-end (симметричное AES-256)

### 4. Wall Posts
**Возможности**:
- Посты на своей стене
- Посты на стене других пользователей
- Комментарии и реакции
- Репосты

### 5. Recommendations System
**Источники**:
- "Из архива": посты других пользователей из прошлого (раскрытые капсулы)
- "Предсказания дня": популярные голосования
- "Возможно знаете": рекомендации на основе связей

**Алгоритм**:
- Content-based filtering
- Collaborative filtering через реакции
- Временной фактор (свежесть)

### 6. Prediction Polls
**Создание**:
- Вопрос (текст)
- Варианты ответов (2-10)
- Дата закрытия голосования
- Категория: спорт, политика, технологии, развлечения, другое

**Голосование**:
- Один выбор
- Опционально: ставка (баллы репутации)
- Результаты видны после закрытия

**Результаты**:
- Победивший вариант
- Распределение голосов (bar chart)
- Топ предсказателей

### 7. User Profiles & Privacy

**Данные профиля**:
- Username (уникальный, неизменяемый)
- Display name
- Bio (до 500 символов)
- Avatar
- Email (зашифрован)
- Creation date
- Reputation score

**Настройки приватности**:
- Профиль: публичный / скрытый / анонимный
- Стенка: кто может писать
- Сообщения: кто может писать
- История: показывать старые посты
- Шифрование: включить/выключить

**Анонимный режим**:
- Все посты без имени
- "Анонимный предсказатель #ID"
- Скрытие из поиска и рекомендаций

---

## Component Inventory

### Header
- Logo (text-based: "TC" в круге)
- Search input (expandable on mobile)
- Notification bell with badge
- User avatar dropdown

### Navigation
- Menu items with icons
- Active state: blue background, bold text
- Collapsible to icons only

### Post Card
- Author info (avatar, name, timestamp)
- Content (text, optional media)
- Action bar: comment, share, bookmark
- Hover: subtle shadow elevation

### Capsule Card (Locked)
- Frosted glass effect
- Clock icon + countdown
- "Frozen" badge
- Lock icon overlay

### Capsule Card (Unlocked)
- Standard post card appearance
- "From the past" badge
- Original lock date shown

### Poll Component
- Question text
- Options as buttons
- Progress bars (after voting)
- End date countdown
- Total votes count

### Message Bubble
- Rounded rectangle
- Sent: blue background, right-aligned
- Received: gray background, left-aligned
- Timestamp below
- Read receipt checkmarks

### Profile Card
- Avatar (large)
- Name + username
- Bio preview
- Stats: posts, followers, following
- Follow/Message buttons

### Input Fields
- Google-style: bottom border only
- Floating label
- Focus: blue bottom border
- Error: red bottom border + message

### Buttons
- Primary: blue filled
- Secondary: outlined
- Ghost: text only
- Icon: circular, subtle hover

### Empty States
- Centered illustration (emoji)
- Helpful message
- CTA button

### Loading States
- Skeleton cards with pulse animation
- Spinner for actions

---

## Technical Approach

### Stack
- **Backend**: Python 3.11+, FastAPI
- **Database**: SQLite + SQLAlchemy (ORM)
- **Scheduler**: APScheduler (delayed messages)
- **Email**: SMTP (aiosmtplib for async)
- **Encryption**: cryptography (Fernet, AES)
- **Auth**: JWT tokens
- **Frontend**: Vanilla HTML/CSS/JS (lightweight)

### Project Structure
```
/home/user/web_immortality/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app entry
│   ├── config.py            # Configuration
│   ├── database.py          # DB setup
│   ├── models/
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── capsule.py
│   │   ├── message.py
│   │   ├── poll.py
│   │   └── post.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── capsule.py
│   │   ├── message.py
│   │   ├── poll.py
│   │   └── post.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── users.py
│   │   ├── capsules.py
│   │   ├── messages.py
│   │   ├── polls.py
│   │   └── posts.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── encryption.py
│   │   ├── email.py
│   │   ├── scheduler.py
│   │   └── recommendations.py
│   └── utils/
│       ├── __init__.py
│       └── security.py
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── app.js
├── templates/
│   └── index.html
├── requirements.txt
├── SPEC.md
└── README.md
```

### API Endpoints

#### Auth
```
POST /api/auth/register     - Регистрация
POST /api/auth/login        - Вход
POST /api/auth/logout       - Выход
POST /api/auth/refresh      - Обновить токен
```

#### Users
```
GET  /api/users/me          - Мой профиль
PUT  /api/users/me          - Обновить профиль
PUT  /api/users/me/privacy  - Настройки приватности
GET  /api/users/{username}  - Чужой профиль
GET  /api/users/search      - Поиск пользователей
POST /api/users/{id}/follow - Подписаться
DELETE /api/users/{id}/follow - Отписаться
```

#### Capsules
```
POST   /api/capsules              - Создать капсулу
GET    /api/capsules              - Список капсул
GET    /api/capsules/{id}         - Получить капсулу
PUT    /api/capsules/{id}         - Обновить (если заблокирована)
DELETE /api/capsules/{id}         - Удалить
GET    /api/capsules/unlocked     - Раскрытые капсулы (лента)
GET    /api/capsules/pending      - Мои ожидающие капсулы
```

#### Messages
```
GET  /api/chats              - Список чатов
POST /api/chats              - Создать чат
GET  /api/chats/{id}         - Сообщения чата
POST /api/chats/{id}/send    - Отправить сообщение
PUT  /api/chats/{id}/read    - Отметить прочитанным
```

#### Polls
```
POST   /api/polls               - Создать голосование
GET    /api/polls               - Список голосований
GET    /api/polls/{id}          - Получить голосование
POST   /api/polls/{id}/vote     - Проголосовать
GET    /api/polls/{id}/results  - Результаты
```

#### Posts (Wall)
```
POST /api/posts              - Создать пост
GET  /api/posts              - Лента постов
GET  /api/posts/{id}         - Получить пост
DELETE /api/posts/{id}       - Удалить
POST /api/posts/{id}/react   - Реакция
POST /api/posts/{id}/comment - Комментарий
GET  /api/wall/{username}    - Стенка пользователя
```

### Data Models

#### User
```python
- id: UUID
- username: str (unique)
- email: str (encrypted)
- password_hash: str
- display_name: str
- bio: str
- avatar_url: str
- is_anonymous: bool
- privacy_level: enum(public, hidden, anonymous)
- encryption_enabled: bool
- public_key: str (optional, for E2E)
- reputation: int
- created_at: datetime
- updated_at: datetime
```

#### Capsule
```python
- id: UUID
- author_id: UUID (FK)
- content: str (encrypted)
- unlock_at: datetime
- unlocked: bool
- unlocked_at: datetime
- type: enum(message, wall_post, poll)
- target_user_id: UUID (optional, for private)
- poll_id: UUID (optional)
- created_at: datetime
```

#### Poll
```python
- id: UUID
- author_id: UUID (FK)
- question: str
- options: JSON
- category: str
- closes_at: datetime
- is_closed: bool
- created_at: datetime
```

#### PollVote
```python
- id: UUID
- poll_id: UUID (FK)
- user_id: UUID (FK)
- option_index: int
- points_stake: int (optional)
- created_at: datetime
```

#### Message
```python
- id: UUID
- chat_id: UUID
- sender_id: UUID
- content: str (encrypted)
- is_read: bool
- created_at: datetime
```

#### Chat
```python
- id: UUID
- type: enum(direct, group)
- participants: JSON
- created_at: datetime
```

#### Post
```python
- id: UUID
- author_id: UUID (FK)
- wall_owner_id: UUID (FK)
- content: str
- is_anonymous: bool
- created_at: datetime
```

### Security
- JWT tokens (access + refresh)
- Bcrypt password hashing
- Fernet symmetric encryption for messages and private data
- Rate limiting on auth endpoints
- Input validation with Pydantic

### Scheduler Jobs
- Every minute: check for unlocked capsules
- Every 5 minutes: close expired polls
- Daily: send email digest (if configured)
