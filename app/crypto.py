"""Криптография: шифрование данных «в покое», слепые индексы, пароли, JWT.

Модель защиты
-------------
* Пароли  — Argon2id (память-жёсткий, устойчив к GPU-перебору).
* Данные  — Fernet (AES-128-CBC + HMAC-SHA256) на ключе, выведенном HKDF из
            мастер-секрета. Шифруются: e-mail, имя, био, тексты сообщений,
            постов, вопросов голосований.
* Поиск   — «слепой индекс»: HMAC-SHA256(ключ_поиска, значение). Позволяет
            искать по e-mail, не храня его в открытом виде.
* Токены  — JWT HS256 с версией токена (мгновенный отзыв всех сессий).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import Text, TypeDecorator

from .config import settings

_password_hasher = PasswordHasher(time_cost=2, memory_cost=64 * 1024, parallelism=2)


def _derive(purpose: str, length: int = 32) -> bytes:
    """Выводим отдельный ключ на каждую задачу из общего мастер-секрета."""
    return HKDF(
        algorithm=hashes.SHA256(),
        length=length,
        salt=b"web-immortality/v1",
        info=purpose.encode(),
    ).derive(settings.secret_key.encode())


_FERNET = Fernet(base64.urlsafe_b64encode(_derive("field-encryption")))
_BLIND_INDEX_KEY = _derive("blind-index")


# ── Симметричное шифрование полей ───────────────────────────────────────────
def encrypt(value: str) -> str:
    return _FERNET.encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _FERNET.decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        # Данные, записанные до включения шифрования, либо чужой ключ.
        return token


def blind_index(value: str) -> str:
    """Детерминированный индекс для поиска по зашифрованному полю."""
    normalized = value.strip().lower().encode()
    return hmac.new(_BLIND_INDEX_KEY, normalized, hashlib.sha256).hexdigest()


class EncryptedText(TypeDecorator):
    """SQLAlchemy-тип: прозрачно шифрует значение при записи в БД."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> str | None:
        if value is None:
            return None
        return encrypt(str(value))

    def process_result_value(self, value: Any, dialect: Any) -> str | None:
        if value is None:
            return None
        return decrypt(value)


# ── Пароли ──────────────────────────────────────────────────────────────────
def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return _password_hasher.verify(stored_hash, password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    try:
        return _password_hasher.check_needs_rehash(stored_hash)
    except (InvalidHashError, ValueError):
        return True


# ── JWT ─────────────────────────────────────────────────────────────────────
def create_access_token(user_id: int, token_version: int) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.access_token_ttl_minutes)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_at


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return None


def random_token(nbytes: int = 24) -> str:
    return secrets.token_urlsafe(nbytes)
