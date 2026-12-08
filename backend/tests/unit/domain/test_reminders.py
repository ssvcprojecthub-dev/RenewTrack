"""§8.2 reminder & escalation rules + DST-safe send time."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.reminders import (
    DueReminder,
    ReminderKind,
    ReminderRule,
    due_reminders,
    scheduled_for_utc,
)

EXPIRY = date(2027, 6, 30)
K = ReminderKind


def at(days_before: int) -> list[DueReminder]:
    return due_reminders(EXPIRY, EXPIRY - timedelta(days=days_before))


def test_nothing_due_before_first_offset() -> None:
    assert at(91) == []


@pytest.mark.parametrize(
    ("days_before", "offset"), [(90, 90), (75, 90), (60, 60), (14, 14), (1, 1), (0, 1)]
)
def test_most_recent_offset_only(days_before: int, offset: int) -> None:
    assert [(r.kind, r.offset_days) for r in at(days_before)] == [(K.REMINDER, offset)]


def test_item_created_late_gets_one_reminder_not_a_burst() -> None:
    # created 20 days before expiry: only the 30-day reminder, never 90/60/30 at once
    assert [r.offset_days for r in at(20)] == [30]


def test_due_on_date() -> None:
    (r,) = at(55)
    assert r.due_on == EXPIRY - timedelta(days=60)


def test_overdue_day_one_reminder_and_manager_escalation() -> None:
    res = due_reminders(EXPIRY, EXPIRY + timedelta(days=1))
    assert {(r.kind, r.offset_days) for r in res} == {(K.REMINDER, -1), (K.ESCALATION_MANAGER, -1)}


@pytest.mark.parametrize(
    ("overdue", "latest"), [(1, -1), (3, -1), (4, -4), (6, -4), (7, -7), (10, -10)]
)
def test_overdue_repeats_every_three_days(overdue: int, latest: int) -> None:
    res = due_reminders(EXPIRY, EXPIRY + timedelta(days=overdue))
    assert [r.offset_days for r in res if r.kind is K.REMINDER] == [latest]


def test_owner_escalation_after_configured_days() -> None:
    rule = ReminderRule(escalate_owner_after_days=5)
    before = due_reminders(EXPIRY, EXPIRY + timedelta(days=4), rule)
    after = due_reminders(EXPIRY, EXPIRY + timedelta(days=5), rule)
    assert K.ESCALATION_OWNER not in {r.kind for r in before}
    assert (K.ESCALATION_OWNER, -5) in {(r.kind, r.offset_days) for r in after}


def test_custom_offsets() -> None:
    rule = ReminderRule(offsets_days=(45, 10))
    assert [r.offset_days for r in due_reminders(EXPIRY, EXPIRY - timedelta(days=30), rule)] == [45]


def test_invalid_rule() -> None:
    with pytest.raises(ValueError):
        ReminderRule(offsets_days=(-1,))
    with pytest.raises(ValueError):
        ReminderRule(overdue_repeat_days=0)


def test_send_time_is_0900_local_in_utc() -> None:
    assert scheduled_for_utc(date(2027, 3, 1), "Asia/Kolkata") == datetime(
        2027, 3, 1, 3, 30, tzinfo=UTC
    )


def test_send_time_handles_dst() -> None:
    # New York: EST (UTC-5) before 14 Mar 2027, EDT (UTC-4) after.
    assert scheduled_for_utc(date(2027, 3, 13), "America/New_York").hour == 14
    assert scheduled_for_utc(date(2027, 3, 15), "America/New_York").hour == 13
