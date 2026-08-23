# TimeCapsule Messenger

Send messages to the future, create prediction polls, and connect with others through time-locked capsules.

## Features

- **Time Capsules**: Create messages that unlock at a future date
- **Prediction Polls**: Make predictions about future events with voting
- **Private Messaging**: Encrypted direct messages
- **Wall Posts**: Share on your wall or others'
- **Recommendations**: Content from the past and trending predictions
- **Privacy Controls**: Anonymity, encryption, and profile visibility

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run the server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Visit http://localhost:8000 to access the application.

## API Documentation

Once running, visit:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Project Structure

```
.
├── app/
│   ├── main.py           # FastAPI application
│   ├── config.py         # Configuration
│   ├── database.py       # Database setup
│   ├── models/           # SQLAlchemy models
│   ├── schemas/          # Pydantic schemas
│   ├── routers/          # API endpoints
│   └── services/         # Business logic
├── static/
│   ├── css/style.css     # Styles
│   └── js/app.js         # Frontend
├── templates/
│   └── index.html        # SPA template
├── requirements.txt
├── SPEC.md               # Full specification
└── README.md
```

## Authentication

The API uses JWT tokens. Register and login to receive tokens:

```bash
# Register
curl -X POST http://localhost:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "test", "email": "test@example.com", "password": "password123"}'

# Login
curl -X POST http://localhost:8000/api/auth/login \
  -d "username=test&password=password123"
```

## Environment Variables

Create a `.env` file:

```env
SECRET_KEY=your-secret-key
FERNET_KEY=your-encryption-key
DATABASE_URL=sqlite:///./timecapsule.db
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password
```

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy
- **Database**: SQLite
- **Scheduler**: APScheduler
- **Encryption**: cryptography (Fernet/AES)
- **Frontend**: Vanilla HTML/CSS/JS
