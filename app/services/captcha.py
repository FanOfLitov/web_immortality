"""Простая арифметическая капча со stateless-подписью."""
from __future__ import annotations

import hashlib
import hmac
import random
import time

from ..crypto import derive_key

_TTL_SECONDS = 15 * 60


def _sign(answer: int, issued_at: int) -> str:
    payload = f"{answer}:{issued_at}".encode("utf-8")
    return hmac.new(derive_key("captcha"), payload, hashlib.sha256).hexdigest()[:32]


def new_captcha() -> tuple[str, str]:
    """Возвращает (captcha_id, вопрос). Ответ в БД не хранится."""
    a = random.randint(2, 9)
    b = random.randint(1, 9)
    if random.random() < 0.5:
        question, answer = f"Сколько будет {a} + {b}?", a + b
    else:
        if b > a:
            a, b = b, a
        question, answer = f"Сколько будет {a} - {b}?", a - b

    issued_at = int(time.time())
    captcha_id = f"{issued_at}.{_sign(answer, issued_at)}"
    return captcha_id, question


def verify_captcha(captcha_id: str, answer: int) -> bool:
    try:
        issued_str, signature = captcha_id.split(".", 1)
        issued_at = int(issued_str)
    except (ValueError, AttributeError):
        return False

    if time.time() - issued_at > _TTL_SECONDS:
        return False
    return hmac.compare_digest(signature, _sign(answer, issued_at))
