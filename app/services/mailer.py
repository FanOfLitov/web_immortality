"""Отправка почты: SMTP или файловый outbox для разработки."""
from __future__ import annotations

import json
import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage

from ..config import settings


class MailError(RuntimeError):
    """Не удалось отправить письмо."""


def send_email(to: str, subject: str, body: str) -> str:
    """Отправляет письмо. Без настроенного SMTP пишет JSON в data/outbox."""
    if not settings.smtp_configured:
        return _write_to_outbox(to, subject, body)

    message = EmailMessage()
    message["From"] = settings.mail_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password or "")
            smtp.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        raise MailError(str(exc)) from exc
    return "smtp"


def _write_to_outbox(to: str, subject: str, body: str) -> str:
    settings.mail_outbox_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    path = settings.mail_outbox_dir / f"{stamp}-{uuid.uuid4().hex[:8]}.json"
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
    return str(path)


def render_owner_email(title: str, url: str, sealed_at: datetime, body: str) -> tuple[str, str]:
    subject = f"Ваша капсула открыта: {title}"
    text = (
        f"Капсула «{title}» вскрыта.\n\n"
        f"Запечатана: {sealed_at:%d.%m.%Y %H:%M} UTC\n"
        f"Ссылка: {url}\n\n"
        f"--- Содержимое ---\n{body}\n"
    )
    return subject, text


def render_observer_email(title: str, url: str, owner: str | None, sealed_at: datetime) -> tuple[str, str]:
    subject = f"Капсула открыта: {title}"
    who = owner or "Аноним"
    text = (
        f"Капсула, за которой вы наблюдали, только что вскрыта.\n\n"
        f"Название: {title}\n"
        f"Автор: {who}\n"
        f"Запечатана: {sealed_at:%d.%m.%Y %H:%M} UTC\n"
        f"Смотреть: {url}\n"
    )
    return subject, text
