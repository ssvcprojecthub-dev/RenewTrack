"""§8.2 reminder & escalation rules + DST-safe send time."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.reminders import (
    DueReminder,
    ReminderKind,
    ReminderRule,
    due_reminders,
    is_optional,
    reminder_day,
    scheduled_for_utc,
    when_text,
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


@pytest.mark.parametrize(
    ("acknowledged", "owners_hear"),
    [(None, 7), (0, 7), (1, 8), (6, 13), (20, 27)],  # days after expiry
)
def test_acknowledging_postpones_the_owners_but_nothing_else(acknowledged, owners_hear) -> None:
    on = None if acknowledged is None else EXPIRY + timedelta(days=acknowledged)

    def due(overdue: int) -> dict[ReminderKind, int]:
        today = EXPIRY + timedelta(days=overdue)
        return {r.kind: r.offset_days for r in due_reminders(EXPIRY, today, ReminderRule(), on)}

    assert K.ESCALATION_OWNER not in due(owners_hear - 1)
    assert due(owners_hear)[K.ESCALATION_OWNER] == -owners_hear
    assert due(owners_hear + 30)[K.ESCALATION_OWNER] == -owners_hear  # the same one
    assert due(1)[K.REMINDER] == due(1)[K.ESCALATION_MANAGER] == -1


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


@pytest.mark.parametrize(
    ("tz", "now", "day"),
    [
        ("UTC", datetime(2027, 3, 1, 8, 59, 59, tzinfo=UTC), date(2027, 2, 28)),
        ("UTC", datetime(2027, 3, 1, 9, tzinfo=UTC), date(2027, 3, 1)),
        # New York changes its clocks on 14 March and 7 November 2027.
        ("America/New_York", datetime(2027, 3, 13, 14, tzinfo=UTC), date(2027, 3, 13)),
        ("America/New_York", datetime(2027, 3, 14, 12, 59, tzinfo=UTC), date(2027, 3, 13)),
        ("America/New_York", datetime(2027, 3, 14, 13, tzinfo=UTC), date(2027, 3, 14)),
        ("America/New_York", datetime(2027, 11, 7, 13, 59, tzinfo=UTC), date(2027, 11, 6)),
        ("America/New_York", datetime(2027, 11, 7, 14, tzinfo=UTC), date(2027, 11, 7)),
        # Already the next day there.
        ("Pacific/Auckland", datetime(2027, 6, 1, 21, tzinfo=UTC), date(2027, 6, 2)),
    ],
)
def test_the_day_starts_at_nine_local_time(tz, now, day) -> None:
    assert reminder_day(now, tz) == day


@pytest.mark.parametrize("tz", ["America/New_York", "Europe/London", "Asia/Kolkata"])
def test_every_day_of_a_year_comes_exactly_once(tz) -> None:
    now, days = datetime(2027, 1, 1, tzinfo=UTC), []
    while now.year == 2027:  # as the planner runs: every 15 minutes
        day = reminder_day(now, tz)
        if not days or days[-1] != day:
            days.append(day)
            assert len(days) == 1 or now == scheduled_for_utc(day, tz)
        now += timedelta(minutes=15)
    assert days == [days[0] + timedelta(days=n) for n in range(len(days))]
    assert len(days) >= 365


def test_only_early_reminders_are_optional() -> None:
    assert [o for o in (90, 31, 30, 7, 1, -1, -4) if is_optional(K.REMINDER, o)] == [90, 31]
    assert not is_optional(K.ESCALATION_MANAGER, -1)
    assert not is_optional(K.ESCALATION_OWNER, -7)


@pytest.mark.parametrize(
    ("days", "text"),
    [
        (30, "expires in 30 days"),
        (2, "expires in 2 days"),
        (1, "expires tomorrow"),
        (0, "expires today"),
        (-1, "expired yesterday"),
        (-4, "expired 4 days ago"),
    ],
)
def test_when_text(days, text) -> None:
    assert when_text(days) == text
