"""Invitation state rules and email content (US-03, RT-159)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.invitations import InviteState, invite_state
from app.services.invitations import build_invite_email

NOW = datetime(2026, 12, 21, 12, tzinfo=UTC)
LATER, EARLIER = NOW + timedelta(seconds=1), NOW - timedelta(seconds=1)


@pytest.mark.parametrize(
    ("accepted", "revoked", "expires", "expected"),
    [
        (None, None, LATER, InviteState.PENDING),
        (None, None, NOW, InviteState.EXPIRED),
        (None, None, EARLIER, InviteState.EXPIRED),
        (None, EARLIER, LATER, InviteState.REVOKED),
        (EARLIER, None, EARLIER, InviteState.ACCEPTED),
    ],
)
def test_invite_state(accepted, revoked, expires, expected):
    state = invite_state(accepted_at=accepted, revoked_at=revoked, expires_at=expires, now=NOW)
    assert state is expected


def _email(organization="Acme Clinic", inviter="Priya"):
    return build_invite_email(
        to="new@example.com",
        organization_name=organization,
        inviter_name=inviter,
        role="manager",
        raw_token="tok-123",
    )


def test_email_says_who_what_and_until_when():
    msg = _email()
    assert msg.to == "new@example.com"
    assert msg.subject == "Join Acme Clinic on RenewTrack"
    for body in (msg.text, msg.html or ""):
        assert "Priya has invited you to join Acme Clinic on RenewTrack as manager." in body
        assert "/accept-invite?token=tok-123" in body
        assert "7 days" in body


def test_names_cannot_inject_headers_or_markup():
    msg = _email(organization="Evil\r\nBcc: all@example.com", inviter="<img src=x>")
    assert "\n" not in msg.subject
    assert "\r" not in msg.subject
    assert "<img" not in (msg.html or "")
