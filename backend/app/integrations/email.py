"""Email delivery behind an interface so providers (and later SMS/WhatsApp) can be swapped."""

from __future__ import annotations

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr
from typing import Protocol

import structlog

from app.core.config import Settings, get_settings
from app.core.logging import mask_email

log = structlog.get_logger()


@dataclass(frozen=True, slots=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str
    html: str | None = None


class TransientEmailError(Exception):
    """Retryable (timeouts, 4xx SMTP, provider 5xx)."""


class PermanentEmailError(Exception):
    """Not retryable (invalid address, hard bounce)."""


class EmailSender(Protocol):
    def send(self, msg: OutgoingEmail) -> str | None:
        """Send and return the provider message id, if any."""


class ConsoleEmailSender:
    def send(self, msg: OutgoingEmail) -> str | None:
        log.info("email.console", to=mask_email(msg.to), subject=msg.subject, body=msg.text)
        return None


class SmtpEmailSender:
    def __init__(self, s: Settings) -> None:
        self.s = s

    def send(self, msg: OutgoingEmail) -> str | None:
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = self.s.EMAIL_FROM, msg.to, msg.subject
        domain = parseaddr(self.s.EMAIL_FROM)[1].partition("@")[2]
        m["Message-ID"] = make_msgid(domain=domain or None)
        m.set_content(msg.text)
        if msg.html:
            m.add_alternative(msg.html, subtype="html")
        try:
            with smtplib.SMTP(self.s.SMTP_HOST, self.s.SMTP_PORT, timeout=15) as smtp:
                if self.s.SMTP_TLS:
                    smtp.starttls()
                if self.s.SMTP_USER and self.s.SMTP_PASSWORD:
                    smtp.login(self.s.SMTP_USER, self.s.SMTP_PASSWORD.get_secret_value())
                smtp.send_message(m)
        except smtplib.SMTPRecipientsRefused as exc:
            # 4xx means "try again later", e.g. greylisting or a full mailbox.
            if any(400 <= code < 500 for code, _ in exc.recipients.values()):
                raise TransientEmailError(str(exc)) from exc
            raise PermanentEmailError(str(exc)) from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise TransientEmailError(str(exc)) from exc
        return m.get("Message-ID")


def get_email_sender() -> EmailSender:
    s = get_settings()
    return SmtpEmailSender(s) if s.EMAIL_BACKEND == "smtp" else ConsoleEmailSender()
