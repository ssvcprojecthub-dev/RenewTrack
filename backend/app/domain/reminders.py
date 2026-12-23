"""Reminder & escalation scheduling rules (PRD §8.2, US-20, US-21, US-23).

``due_reminders`` returns the reminders that *should exist* for a cycle as of
``today_local``. The planner inserts them with ON CONFLICT DO NOTHING on
(cycle_id, kind, offset_days, channel, recipient), so returning an already-sent
reminder again is harmless — that is what makes the engine idempotent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

DEFAULT_OFFSETS: tuple[int, ...] = (90, 60, 30, 14, 7, 1)
DEFAULT_SEND_TIME = time(9, 0)
# People may turn off emails about expiry dates further away than this.
OPTIONAL_BEYOND_DAYS = 30


class ReminderKind(StrEnum):
    REMINDER = "reminder"
    ESCALATION_MANAGER = "escalation_manager"
    ESCALATION_OWNER = "escalation_owner"


@dataclass(frozen=True, slots=True)
class ReminderRule:
    offsets_days: tuple[int, ...] = DEFAULT_OFFSETS
    overdue_repeat_days: int = 3
    escalate_owner_after_days: int = 7

    def __post_init__(self) -> None:
        if any(o < 0 for o in self.offsets_days):
            raise ValueError("offsets must be >= 0 days before expiry")
        if self.overdue_repeat_days <= 0:
            raise ValueError("overdue_repeat_days must be > 0")
        if self.escalate_owner_after_days < 1:
            raise ValueError("escalate_owner_after_days must be >= 1")


@dataclass(frozen=True, slots=True, order=True)
class DueReminder:
    """A reminder that is due. ``offset_days`` > 0 before expiry, < 0 overdue."""

    kind: ReminderKind
    offset_days: int
    due_on: date = field(compare=False)


def due_reminders(
    expiry_date: date,
    today_local: date,
    rule: ReminderRule = ReminderRule(),
    acknowledged_on: date | None = None,
) -> list[DueReminder]:
    """Reminders due on or before ``today_local`` for one active cycle.

    Pre-expiry: only the *most recent* passed offset is returned, so an item
    created 20 days before expiry gets the 30-day reminder once, not a burst
    of 90/60/30. (Earlier offsets that were already sent are in the log and
    are unaffected.)

    Overdue: day 1 after expiry and every ``overdue_repeat_days`` after that,
    plus escalations. Only the latest overdue repeat is returned.

    When someone acknowledged that they are working on it, the owners hear about it that many
    days after the acknowledgement instead: it buys time, but never silences the escalation.
    """
    days_left = (expiry_date - today_local).days
    result: list[DueReminder] = []

    if days_left >= 0:
        passed = [o for o in rule.offsets_days if o >= days_left]
        if passed:
            o = min(passed)  # the closest offset already reached
            result.append(DueReminder(ReminderKind.REMINDER, o, expiry_date - timedelta(days=o)))
        return result

    days_overdue = -days_left  # >= 1
    # Overdue repeats fire on day 1, 1+k, 1+2k, ...
    steps = (days_overdue - 1) // rule.overdue_repeat_days
    latest_overdue_day = 1 + steps * rule.overdue_repeat_days
    result.append(
        DueReminder(
            ReminderKind.REMINDER,
            -latest_overdue_day,
            expiry_date + timedelta(days=latest_overdue_day),
        )
    )
    result.append(DueReminder(ReminderKind.ESCALATION_MANAGER, -1, expiry_date + timedelta(days=1)))
    owner_day = max(expiry_date, acknowledged_on or expiry_date) + timedelta(
        days=rule.escalate_owner_after_days
    )
    if today_local >= owner_day:
        result.append(
            DueReminder(ReminderKind.ESCALATION_OWNER, -(owner_day - expiry_date).days, owner_day)
        )
    return result


def is_optional(kind: ReminderKind, offset_days: int) -> bool:
    """May people opt out of it? Never of overdue reminders and escalations."""
    return kind is ReminderKind.REMINDER and offset_days > OPTIONAL_BEYOND_DAYS


def inbox_text(title: str, location: str, expiry: date, days_left: int) -> str:
    """For the inbox, where it may be read much later: names the date, not the days left."""
    verb = "expired" if days_left < 0 else "expires"
    return f"“{title}” at {location} {verb} on {expiry.day} {expiry:%B %Y}."


def responsible_text(name: str | None) -> str:
    """For an escalation: whom to ask."""
    return f"Responsible person: {name}." if name else "The responsible person has left."


def when_text(days_left: int) -> str:
    """How an email says it: "expires in 30 days"."""
    if days_left < 0:
        return "expired yesterday" if days_left == -1 else f"expired {-days_left} days ago"
    if days_left <= 1:
        return "expires tomorrow" if days_left else "expires today"
    return f"expires in {days_left} days"


def reminder_day(now_utc: datetime, tz_name: str) -> date:
    """The latest local date whose reminders may go out: today, once it is 09:00 there."""
    today = now_utc.astimezone(ZoneInfo(tz_name)).date()
    if now_utc < scheduled_for_utc(today, tz_name):
        today -= timedelta(days=1)
    return today


def scheduled_for_utc(due_on: date, tz_name: str, send_time: time = DEFAULT_SEND_TIME) -> datetime:
    """Convert a local due date to the UTC instant it should be sent (09:00 local).

    zoneinfo resolves DST correctly, including days with a gap or overlap.
    """
    local = datetime.combine(due_on, send_time, tzinfo=ZoneInfo(tz_name))
    return local.astimezone(ZoneInfo("UTC"))
