"""Email sender selection and SMTP error mapping (no network)."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any, ClassVar

import pytest
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.integrations import email as email_mod
from app.integrations.email import (
    ConsoleEmailSender,
    OutgoingEmail,
    PermanentEmailError,
    SmtpEmailSender,
    TransientEmailError,
    get_email_sender,
)

MSG = OutgoingEmail(to="asha@example.com", subject="Renewal due", text="Hi", html="<p>Hi</p>")


class FakeSMTP:
    """Records calls; optionally raises from send_message."""

    instances: ClassVar[list[FakeSMTP]] = []
    raise_on_send: ClassVar[Exception | None] = None

    def __init__(self, host: str, port: int, timeout: int) -> None:
        self.host, self.port, self.timeout = host, port, timeout
        self.calls: list[str] = []
        self.sent: list[EmailMessage] = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> FakeSMTP:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.calls.append("quit")

    def starttls(self) -> None:
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(f"login:{user}:{password}")

    def send_message(self, m: EmailMessage) -> None:
        if FakeSMTP.raise_on_send is not None:
            raise FakeSMTP.raise_on_send
        self.sent.append(m)


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSMTP]:
    FakeSMTP.instances = []
    FakeSMTP.raise_on_send = None
    monkeypatch.setattr(email_mod.smtplib, "SMTP", FakeSMTP)
    return FakeSMTP


def _settings(**overrides: Any) -> Settings:
    return get_settings().model_copy(update=overrides)


def test_console_sender_returns_no_message_id() -> None:
    assert ConsoleEmailSender().send(MSG) is None


def test_smtp_sender_sends_multipart_message_without_auth() -> None:
    sender = SmtpEmailSender(
        _settings(
            SMTP_HOST="mail",
            SMTP_PORT=2525,
            SMTP_TLS=False,
            EMAIL_FROM="RenewTrack <no-reply@renewtrack.test>",
        )
    )

    message_id = sender.send(MSG)
    assert message_id and message_id.endswith("@renewtrack.test>")
    assert FakeSMTP.instances[0].sent[0]["Message-ID"] == message_id
    smtp = FakeSMTP.instances[0]
    assert (smtp.host, smtp.port) == ("mail", 2525)
    assert smtp.calls == ["quit"]
    sent = smtp.sent[0]
    assert sent["To"] == "asha@example.com"
    assert sent["Subject"] == "Renewal due"
    assert sent.is_multipart()


def test_smtp_sender_uses_tls_and_login_when_configured() -> None:
    sender = SmtpEmailSender(
        _settings(SMTP_TLS=True, SMTP_USER="bot", SMTP_PASSWORD=SecretStr("pw"))
    )

    sender.send(OutgoingEmail(to="a@example.com", subject="s", text="plain only"))

    smtp = FakeSMTP.instances[0]
    assert smtp.calls[:2] == ["starttls", "login:bot:pw"]
    assert not smtp.sent[0].is_multipart()


def test_refused_recipient_is_permanent() -> None:
    FakeSMTP.raise_on_send = smtplib.SMTPRecipientsRefused({"a@example.com": (550, b"no")})

    with pytest.raises(PermanentEmailError):
        SmtpEmailSender(_settings()).send(MSG)


def test_a_recipient_refused_for_now_is_transient() -> None:
    FakeSMTP.raise_on_send = smtplib.SMTPRecipientsRefused({"a@example.com": (451, b"later")})

    with pytest.raises(TransientEmailError):
        SmtpEmailSender(_settings()).send(MSG)


@pytest.mark.parametrize(
    "exc", [smtplib.SMTPServerDisconnected("gone"), TimeoutError("slow"), ConnectionRefusedError()]
)
def test_other_failures_are_transient(exc: Exception) -> None:
    FakeSMTP.raise_on_send = exc

    with pytest.raises(TransientEmailError):
        SmtpEmailSender(_settings()).send(MSG)


@pytest.mark.parametrize(
    ("backend", "expected"), [("smtp", SmtpEmailSender), ("console", ConsoleEmailSender)]
)
def test_get_email_sender_follows_settings(
    monkeypatch: pytest.MonkeyPatch, backend: str, expected: type
) -> None:
    monkeypatch.setattr(email_mod, "get_settings", lambda: _settings(EMAIL_BACKEND=backend))

    assert isinstance(get_email_sender(), expected)
