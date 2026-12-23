"""Planning and sending reminders against the real database (US-21, RT-290, RT-291, RT-293)."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy import select, update

from app.db.session import SystemSessionLocal, tenant_session
from app.integrations.email import PermanentEmailError, TransientEmailError
from app.models import Membership, Notification, ReminderLog, User
from app.services.reminders import ReminderPlanner, close_stuck, deliver
from app.workers.tasks import reminders as tasks
from tests.api.test_access_rules import A, _no_throttle, client, loc, member, owner
from tests.api.test_items import body, create, edit
from tests.api.test_role_views import _user_id

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db
EXPIRY = date(2031, 6, 30)


class Mailer:
    """Fails with the given errors first, one for each try."""

    def __init__(self, *errors):
        self.errors, self.mails = list(errors), []

    def send(self, msg):
        if self.errors:
            raise self.errors.pop(0)
        self.mails.append(msg)
        return "<id@test>"


class Org:
    def __init__(self):
        self.h, user = owner()
        self.id, self.me = UUID(user["organization_id"]), user["id"]
        self.here = loc(self.h, "Main Clinic")

    def item(self, expiry=EXPIRY, person=None, **changes):
        data = body(self.h, self.here, person or self.me, expiry_date=str(expiry), **changes)
        r = create(self.h, data)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def post(self, path, **json):
        r = client().post(f"{A}{path}", headers=self.h, json=json)
        assert r.status_code == 200, r.text

    def plan(self, now, *, lost=False):
        """Rows are stamped with the real time: bring them to ``now``, or 31 minutes before."""
        touched = now - timedelta(minutes=31 if lost else 0)
        with SystemSessionLocal() as s, s.begin():
            s.execute(
                update(ReminderLog)
                .where(ReminderLog.organization_id == self.id, ReminderLog.status == "pending")
                .values(updated_at=touched)
            )
        with tenant_session(self.id) as s:
            return ReminderPlanner(s, self.id, at(now)).plan()

    def send(self, id_, mailer, now=datetime(2031, 6, 23, 9, tzinfo=UTC)):
        return deliver(self.id, id_, mailer, at(now))

    def rows(self, channel="email"):
        with SystemSessionLocal() as s:
            return s.scalars(
                select(ReminderLog)
                .where(ReminderLog.organization_id == self.id, ReminderLog.channel == channel)
                .order_by(ReminderLog.offset_days.desc())
            ).all()

    def seen(self):
        return [(r.offset_days, r.status) for r in self.rows()]


def at(now):
    return SimpleNamespace(now_utc=lambda: now)


def before(days, hour=9):
    """That many days before the expiry date, in UTC."""
    return datetime(2031, 6, 30, hour, tzinfo=UTC) - timedelta(days=days)


@pytest.fixture
def org():
    return Org()


def test_one_email_per_step_from_first_reminder_to_overdue(org):
    org.item(reference_number="FSC/42")
    mailer = Mailer()
    for hours in range(24 * 100, -24 * 6, -6):  # four times a day, for 106 days
        now = before(0) - timedelta(hours=hours)
        for id_ in org.plan(now):
            org.send(id_, mailer, now)
    subjects = [m.subject.removeprefix("Fire permit ") for m in mailer.mails]
    assert subjects == [
        *(f"expires in {n} days" for n in (90, 60, 30, 14, 7)),
        "expires tomorrow",
        "expired yesterday",
        "expired 4 days ago",
    ]
    assert {s for _, s in org.seen()} == {"sent"}
    row = org.rows()[0]
    assert (row.attempts, row.provider_message_id) == (1, "<id@test>")
    assert row.sent_at == row.scheduled_for == before(90)


def test_what_the_email_says(org):
    item = org.item(title="Lift <b>permit</b>", reference_number="L/7")
    mailer = Mailer()
    (id_,) = org.plan(before(60))
    org.send(id_, mailer, before(60))
    (mail,) = mailer.mails
    link = f"/items/{item}"
    for part in ("Main Clinic", "30 June 2031", "L/7", "Org X", link, "/notifications"):
        assert part in mail.text and part in mail.html, part
    assert "Lift &lt;b&gt;permit&lt;/b&gt;" in mail.html and "<b>permit" not in mail.html
    (id_,) = org.plan(before(-1))
    org.send(id_, mailer, before(-1))
    assert "/notifications" not in mailer.mails[1].text  # cannot be turned off
    assert "Renew it as soon as possible" in mailer.mails[1].text


def test_planning_again_or_at_the_same_time_adds_nothing(org):
    now = datetime.now(UTC)  # new rows get the real time
    for _ in range(5):
        org.item(now.date() + timedelta(days=5))
    with ThreadPoolExecutor(4) as pool:
        ids = [i for found in pool.map(lambda _: org.plan(now), range(4)) for i in found]
    assert len(ids) == len(set(ids)) == 5
    assert org.plan(now) == []
    assert org.seen() == [(7, "pending")] * 5


def test_two_workers_never_send_the_same_reminder(org):
    org.item()
    (id_,) = org.plan(before(7))
    inside, go_on = threading.Event(), threading.Event()

    class Slow(Mailer):
        def send(self, msg):
            inside.set()
            assert go_on.wait(10)
            return super().send(msg)

    slow, others = Slow(), Mailer()
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(org.send, id_, slow)
        assert inside.wait(10)
        for _ in range(3):  # the queue delivers it again while it is being sent
            org.send(id_, others)
        go_on.set()
        first.result(10)
    org.send(id_, others)  # and once more afterwards
    assert (len(slow.mails), len(others.mails)) == (1, 0)
    assert org.seen() == [(7, "sent")]


def test_a_crash_while_sending_is_reported_not_repeated(org):
    org.item()
    (id_,) = org.plan(before(7))

    class Killed(BaseException):
        pass

    with pytest.raises(Killed):
        org.send(id_, Mailer(Killed()))
    again = Mailer()
    org.send(id_, again)
    assert org.plan(before(7)) == [] and again.mails == []
    assert org.seen() == [(7, "sending")]
    with SystemSessionLocal() as s, s.begin():
        assert close_stuck(s, at(datetime.now(UTC) + timedelta(minutes=50))) == 0
        assert close_stuck(s, at(datetime.now(UTC) + timedelta(minutes=70))) >= 1
    (row,) = org.rows()
    assert row.status == "failed" and "may have been sent" in row.last_error


def test_a_lost_task_is_picked_up_again(org):
    org.item()
    (id_,) = org.plan(before(7))
    assert org.plan(before(7)) == []
    assert org.plan(before(7), lost=True) == [id_]


def test_temporary_failures_are_tried_three_more_times(org):
    org.item()
    (id_,) = org.plan(before(7))
    down = [TransientEmailError("busy")] * 4
    assert [org.send(id_, Mailer(e)) for e in down] == [60, 300, 1500, None]
    (row,) = org.rows()
    assert (row.status, row.attempts, row.last_error) == (
        "failed",
        4,
        "TransientEmailError: busy",
    )


def test_a_retry_that_works_clears_the_error(org):
    org.item()
    (id_,) = org.plan(before(7))
    mailer = Mailer(TransientEmailError("busy"))
    assert org.send(id_, mailer) == 60
    assert org.seen() == [(7, "pending")]
    assert org.send(id_, mailer) is None
    (row,) = org.rows()
    assert (row.status, row.attempts, row.last_error, len(mailer.mails)) == ("sent", 2, None, 1)


def test_an_unexpected_error_is_not_retried(org):
    org.item()
    (id_,) = org.plan(before(7))
    assert org.send(id_, Mailer(ValueError("bad header"))) is None
    assert org.seen() == [(7, "failed")]


def test_a_bounce_tells_owners_and_admins(org):
    admin = _user_id(member(str(org.id), "admin")[0])
    staff = _user_id(member(str(org.id), "staff", [org.here])[0])
    item = org.item(person=staff)
    (id_,) = org.plan(before(7))
    org.send(id_, Mailer(PermanentEmailError("no such mailbox")))
    assert org.seen() == [(7, "bounced")]
    with SystemSessionLocal() as s:
        notes = s.scalars(
            select(Notification).where(
                Notification.organization_id == org.id, Notification.kind == "undeliverable"
            )
        ).all()
    assert {str(n.user_id) for n in notes} == {org.me, admin}
    assert {str(n.item_id) for n in notes} == {item}
    assert "“Fire permit” could not be delivered to Mem Ber" in notes[0].message


@pytest.mark.parametrize("change", ["renew", "archive", "deactivate"])
def test_a_planned_reminder_is_dropped_when_it_no_longer_applies(org, change):
    staff_h, mid = member(str(org.id), "staff", [org.here])
    item = org.item(person=_user_id(staff_h))
    (id_,) = org.plan(before(7))
    if change == "renew":
        org.post(f"/items/{item}/renew", new_expiry_date="2032-06-30")
    elif change == "archive":
        org.post(f"/items/{item}/archive")
    else:
        with SystemSessionLocal() as s, s.begin():
            s.get(Membership, UUID(mid)).status = "deactivated"
    # Even if the planner read the item just before the change.
    with SystemSessionLocal() as s, s.begin():
        s.get(ReminderLog, id_).status = "pending"
    mailer = Mailer()
    org.send(id_, mailer)
    assert mailer.mails == [] and org.seen() == [(7, "cancelled")]


def test_renewing_starts_the_schedule_of_the_new_cycle(org):
    item = org.item()
    org.plan(before(7))
    org.post(f"/items/{item}/renew", new_expiry_date="2032-06-30")
    assert org.seen() == [(7, "cancelled")]
    assert org.plan(before(7)) == []  # a year to go
    new = datetime(2032, 6, 30, 9, tzinfo=UTC)
    assert len(org.plan(new - timedelta(days=90))) == 1
    assert org.seen() == [(90, "pending"), (7, "cancelled")]
    assert len({r.cycle_id for r in org.rows()}) == 2


def test_archived_items_have_no_reminders(org):
    item = org.item()
    org.post(f"/items/{item}/archive")
    assert org.plan(before(7)) == []
    org.post(f"/items/{item}/unarchive")
    assert len(org.plan(before(7))) == 1


def test_schedules_of_the_organization_and_of_an_item(org):
    usual, special = org.item(), org.item()
    c = client()
    c.patch(f"{A}/settings/reminders", headers=org.h, json={"offsets_days": [40]})
    c.patch(f"{A}/items/{special}/reminder-rule", headers=org.h, json={"offsets_days": [200]})
    assert len(org.plan(before(200))) == 1
    assert len(org.plan(before(41))) == 0
    assert len(org.plan(before(40))) == 1
    assert {(str(r.item_id), r.offset_days) for r in org.rows()} == {(special, 200), (usual, 40)}


def test_a_new_schedule_never_goes_back_a_step(org):
    org.item()

    def schedule(**changes):
        client().patch(f"{A}/settings/reminders", headers=org.h, json=changes)

    assert len(org.plan(before(20))) == 1  # the 30-day one
    schedule(offsets_days=[60, 7])  # 60 is now the latest step that has passed
    assert org.plan(before(20)) == []
    schedule(offsets_days=[60, 25, 7])  # a later one is new
    assert len(org.plan(before(20))) == 1
    assert len(org.plan(before(-7))) == 1  # -7
    schedule(overdue_repeat_days=5)  # -1, -6, -11
    assert org.plan(before(-8)) == []
    assert len(org.plan(before(-11))) == 1
    assert [o for o, _ in org.seen()] == [30, 25, -7, -11]


def test_a_new_responsible_person_hears_about_it(org):
    item = org.item()
    org.plan(before(7))
    staff = _user_id(member(str(org.id), "staff", [org.here])[0])
    assert edit(org.h, item, responsible_user_id=staff).status_code == 200
    assert len(org.plan(before(6))) == 1
    assert {str(r.recipient_user_id) for r in org.rows()} == {org.me, staff}


def test_owners_get_it_when_the_responsible_person_has_left(org):
    staff_h, mid = member(str(org.id), "staff", [org.here])
    org.item(person=_user_id(staff_h))
    with SystemSessionLocal() as s, s.begin():
        s.get(Membership, UUID(mid)).status = "deactivated"
    (id_,) = org.plan(before(7))
    mailer = Mailer()
    org.send(id_, mailer)
    assert [str(r.recipient_user_id) for r in org.rows()] == [org.me]
    assert "the responsible person has left" in mailer.mails[0].text


def test_opting_out_stops_only_the_early_reminders(org):
    org.item()
    with SystemSessionLocal() as s, s.begin():
        s.get(User, UUID(org.me)).email_opt_out_noncritical = True
    for days in (90, 60, 30, 14, 7, 1, -1, -4):
        org.plan(before(days))
    assert [o for o, _ in org.seen()] == [30, 14, 7, 1, -1, -4]


@pytest.mark.parametrize(
    ("tz", "due"),
    [
        ("Asia/Kolkata", datetime(2031, 6, 23, 3, 30, tzinfo=UTC)),
        ("America/Los_Angeles", datetime(2031, 6, 23, 16, tzinfo=UTC)),
        ("Pacific/Kiritimati", datetime(2031, 6, 22, 19, tzinfo=UTC)),
        ("Pacific/Pago_Pago", datetime(2031, 6, 23, 20, tzinfo=UTC)),
    ],
)
def test_reminders_go_out_at_nine_at_the_location(org, tz, due):
    r = client().patch(f"{A}/locations/{org.here}", headers=org.h, json={"timezone": tz})
    assert r.status_code == 200, r.text
    org.item()
    assert len(org.plan(before(12, 0))) == 1  # the 14-day one, so that only 7 is left
    assert org.plan(due - timedelta(seconds=1)) == []
    assert len(org.plan(due)) == 1
    assert org.rows()[-1].scheduled_for == due


def test_other_organizations_are_left_alone(org):
    other = Org()
    other.item()
    (id_,) = other.plan(before(7))
    assert org.plan(before(7)) == []
    mailer = Mailer()
    org.send(id_, mailer)
    assert mailer.mails == [] and other.seen() == [(7, "pending")]


def test_the_tasks_do_all_of_it(org, monkeypatch):
    """One tick for real: beat's task, the queue (run in place) and a worker's task."""
    soon = datetime.now(UTC).date() + timedelta(days=5)
    org.item(soon)
    broken = Org()
    broken.item(soon)
    mailer, waits = Mailer(TransientEmailError("busy")), []
    plan = ReminderPlanner.plan

    def sometimes(self):
        if self.organization_id == broken.id:
            raise RuntimeError("broken organization")
        return plan(self) if self.organization_id == org.id else []

    def enqueue(args, countdown=0):
        waits.append(countdown)
        tasks.send_reminder(*args)

    monkeypatch.setattr(ReminderPlanner, "plan", sometimes)
    monkeypatch.setattr(tasks, "get_email_sender", lambda: mailer)
    monkeypatch.setattr(tasks.send_reminder, "delay", lambda *a: enqueue(a))
    monkeypatch.setattr(tasks.send_reminder, "apply_async", enqueue)
    assert tasks.plan_reminders() == 1
    assert tasks.plan_reminders() == 0
    assert waits == [0, 60]
    assert [m.subject.split(" expires")[0] for m in mailer.mails] == ["Fire permit"]
    assert org.seen() == [(7, "sent")]
    assert tasks.detect_stuck() >= 0
