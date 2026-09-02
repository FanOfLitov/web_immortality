"""Шифрование полей, слепые индексы, пароли и JWT."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import String, TypeDecorator

from .config import settings

_password_hasher = PasswordHasher(time_cost=2, memory_cost=64 * 1024, parallelism=2)


def derive_key(purpose: str, length: int = 32) -> bytes:
    """HKDF: отдельный ключ на каждую задачу из общего secret_key."""
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=length,
        salt=b"the-time-capsule",
        info=purpose.encode("utf-8"),
    )
    return hkdf.derive(settings.secret_key.encode("utf-8"))


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(derive_key("field-encryption")))


def encrypt_text(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_text(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        # Ключ сменился или данные повреждены — не роняем всё приложение.
        return ""


class EncryptedText(TypeDecorator):
    """Прозрачно шифрует строковое поле при записи в БД."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> str | None:
        if value is None:
            return None
        return encrypt_text(str(value))

    def process_result_value(self, value: Any, dialect: Any) -> str | None:
        if value is None:
            return None
        return decrypt_text(value)


def blind_index(value: str) -> str:
    """Детерминированный HMAC для поиска по зашифрованному полю."""
    normalized = value.strip().lower().encode("utf-8")
    return hmac.new(derive_key("blind-index"), normalized, hashlib.sha256).hexdigest()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _password_hasher.verify(hashed, password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def random_token(length: int = 16) -> str:
    return secrets.token_urlsafe(length)[:length]


def capsule_slug() -> str:
    """32-символьный hex — как ?c=<hash> в оригинале."""
    return secrets.token_hex(16)


def create_access_token(user_id: int, token_version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_ttl_minutes)).timestamp()),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, derive_key("jwt-signing"), algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, derive_key("jwt-signing"), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
