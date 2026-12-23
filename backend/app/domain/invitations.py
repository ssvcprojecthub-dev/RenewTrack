"""Whether an invitation can still be accepted (US-03). Pure rules, no I/O."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum


class InviteState(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"
    EXPIRED = "expired"


def invite_state(
    *,
    accepted_at: datetime | None,
    revoked_at: datetime | None,
    expires_at: datetime,
    now: datetime,
) -> InviteState:
    if accepted_at is not None:
        return InviteState.ACCEPTED
    if revoked_at is not None:
        return InviteState.REVOKED
    return InviteState.EXPIRED if expires_at <= now else InviteState.PENDING
