"""Emails that carry a link someone needs: invitations and email confirmation."""

from __future__ import annotations

from html import escape

from app.core.errors import AppError, ErrorCode
from app.integrations.email import (
    OutgoingEmail,
    PermanentEmailError,
    TransientEmailError,
    get_email_sender,
)


def one_line(text: str) -> str:
    """User-typed names go into subjects: collapse whitespace so none can add mail headers."""
    return " ".join(text.split())


def link_email(
    *, to: str, subject: str, intro: list[str], button: str, url: str, footer: list[str]
) -> OutgoingEmail:
    lead, small = "\n".join(intro), "\n".join(footer)
    return OutgoingEmail(
        to=to,
        subject=one_line(subject),
        text=f"Hello,\n\n{lead}\n\n{button}:\n{url}\n\n{small}\n",
        html=(
            '<div style="font-family:Arial,sans-serif;font-size:16px;color:#0f172a">'
            f"<p>Hello,</p><p>{'<br>'.join(map(escape, intro))}</p>"
            f'<p><a href="{escape(url)}" style="display:inline-block;padding:12px 20px;'
            "background:#2563eb;color:#ffffff;border-radius:8px;text-decoration:none;"
            f'font-weight:bold">{escape(button)}</a></p>'
            f'<p style="font-size:14px;color:#475569">{"<br>".join(map(escape, footer))}</p>'
            "</div>"
        ),
    )


def send_or_fail(msg: OutgoingEmail) -> None:
    """Raises if the email cannot be sent, so the caller's transaction saves nothing."""
    try:
        get_email_sender().send(msg)
    except PermanentEmailError as exc:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "The email server rejected this address. Check it and try again.",
            status_code=422,
        ) from exc
    except TransientEmailError as exc:
        raise AppError(
            ErrorCode.INTERNAL_ERROR,
            "The email could not be sent. Try again in a few minutes.",
            status_code=503,
        ) from exc
