"""Отправка почты. Есть SMTP — шлём по-настоящему, нет — пишем в outbox."""
from __future__ import annotations

import json
import logging
import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage

from ..config import settings

logger = logging.getLogger(__name__)


class MailError(RuntimeError):
    """Не удалось доставить письмо — планировщик повторит попытку."""


def _build_message(to: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    msg.set_content(body)
    return msg


def _write_to_outbox(to: str, subject: str, body: str) -> str:
    """Dev-режим: письмо сохраняется файлом, чтобы его можно было проверить."""
    settings.mail_outbox_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    path = settings.mail_outbox_dir / f"{ts}-{uuid.uuid4().hex[:8]}.json"
    path.write_text(
        json.dumps(
            {
                "to": to,
                "from": settings.mail_from,
                "subject": subject,
                "body": body,
                "written_at": datetime.now(timezone.utc).isoformat(),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    logger.info("Письмо сохранено в outbox: %s", path.name)
    return str(path)


def send_email(to: str, subject: str, body: str) -> str:
    """Возвращает описание транспорта. Бросает MailError при сбое SMTP."""
    if not settings.smtp_configured:
        return f"outbox:{_write_to_outbox(to, subject, body)}"

    msg = _build_message(to, subject, body)
    try:
        if settings.smtp_use_tls:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
                server.starttls()
                if settings.smtp_user:
                    server.login(settings.smtp_user, settings.smtp_password or "")
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
                if settings.smtp_user:
                    server.login(settings.smtp_user, settings.smtp_password or "")
                server.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        raise MailError(f"SMTP: {exc}") from exc
    return f"smtp:{settings.smtp_host}"


def render_capsule_email(sender_label: str, written_at: datetime, body: str) -> str:
    """Текст письма-капсулы: подчёркиваем, что оно из прошлого."""
    written = written_at.strftime("%d.%m.%Y %H:%M UTC")
    return (
        "Это капсула времени из Web Immortality.\n"
        f"Отправитель: {sender_label}\n"
        f"Написано: {written}\n"
        f"Доставлено: {datetime.now(timezone.utc).strftime('%d.%m.%Y %H:%M UTC')}\n"
        "\n"
        "─────────────────────────────\n"
        f"{body}\n"
        "─────────────────────────────\n"
    )
