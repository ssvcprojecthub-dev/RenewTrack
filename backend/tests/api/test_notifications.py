"""The inbox in the app: what gets there, who sees it, and reading it (US-22, RT-297, RT-298)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.db.session import SystemSessionLocal
from app.domain.reminders import inbox_text
from app.models import Membership, User
from tests.api.test_access_rules import A, _no_throttle, client, member
from tests.api.test_items import edit
from tests.api.test_reminder_engine import Mailer, Org, before
from tests.api.test_role_views import _user_id

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db


@pytest.fixture
def org():
    return Org()


def inbox(headers, **params):
    r = client().get(f"{A}/notifications", headers=headers, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def messages(headers):
    return [n["message"] for n in inbox(headers)["data"]]


def read(headers, id_):
    return client().patch(f"{A}/notifications/{id_}/read", headers=headers)


@pytest.mark.parametrize(("days_left", "verb"), [(7, "expires"), (0, "expires"), (-1, "expired")])
def test_the_message_stays_true_when_read_later(days_left, verb):
    text = inbox_text("Fire permit", "Main Clinic", date(2031, 6, 3), days_left)
    assert text == f"“Fire permit” at Main Clinic {verb} on 3 June 2031."


def test_every_reminder_is_also_in_the_inbox_once(org):
    item = org.item()
    for _ in range(2):
        for days in (90, 7, -1):
            org.plan(before(days))
    found = inbox(org.h)
    assert found["unread_count"] == found["meta"]["total"] == 3
    assert {(n["item_id"], n["kind"], n["read_at"]) for n in found["data"]} == {
        (item, "reminder", None)
    }
    assert messages(org.h) == [
        "“Fire permit” at Main Clinic expired on 30 June 2031.",
        *["“Fire permit” at Main Clinic expires on 30 June 2031."] * 2,
    ]
    assert [(r.offset_days, r.status) for r in org.rows("in_app")] == [
        (90, "sent"),
        (7, "sent"),
        (-1, "sent"),
    ]


def test_it_does_not_depend_on_the_email(org):
    org.item()
    with SystemSessionLocal() as s, s.begin():
        s.get(User, UUID(org.me)).email_opt_out_noncritical = True
    assert org.plan(before(90)) == []  # no email
    assert inbox(org.h)["unread_count"] == 1
    (id_,) = org.plan(before(7))
    org.send(id_, Mailer(ValueError("mail server is down")))
    assert inbox(org.h)["unread_count"] == 2


def test_only_the_person_it_is_for_sees_it(org):
    staff_h, mid = member(str(org.id), "staff", [org.here])
    org.item(person=_user_id(staff_h))
    org.plan(before(7))
    (note,) = inbox(staff_h)["data"]
    assert inbox(org.h)["data"] == []
    other = Org()
    for headers in (org.h, other.h):  # a colleague, and another organization
        assert read(headers, note["id"]).status_code == 404
        assert client().post(f"{A}/notifications/read-all", headers=headers).json() == {
            "updated": 0
        }
    assert inbox(staff_h)["unread_count"] == 1
    # Once they have left, the owners get the next one.
    with SystemSessionLocal() as s, s.begin():
        s.get(Membership, UUID(mid)).status = "deactivated"
    org.plan(before(1))
    assert inbox(org.h)["unread_count"] == 1


def test_mark_read(org):
    org.item()
    org.item(title="Lift permit")
    org.plan(before(7))
    first = inbox(org.h)["data"][0]["id"]
    done = read(org.h, first)
    assert done.status_code == 200 and done.json()["read_at"]
    assert read(org.h, first).json()["read_at"] == done.json()["read_at"]  # when it was first read
    assert inbox(org.h)["unread_count"] == 1
    for updated in (1, 0):
        r = client().post(f"{A}/notifications/read-all", headers=org.h)
        assert r.json() == {"updated": updated}
    assert inbox(org.h)["unread_count"] == 0
    assert read(org.h, uuid4()).status_code == 404


def test_pages(org):
    for n in range(5):
        org.item(title=f"Permit {n}")
    org.plan(before(7))
    pages = [inbox(org.h, page=p, page_size=2) for p in (1, 2, 3, 4)]
    assert [len(p["data"]) for p in pages] == [2, 2, 1, 0]
    assert len({n["id"] for p in pages for n in p["data"]}) == 5
    assert {(p["unread_count"], p["meta"]["total"]) for p in pages} == {(5, 5)}
    for bad in ({"page": 0}, {"page_size": 101}, {"unknown": 1}):
        r = client().get(f"{A}/notifications", headers=org.h, params=bad)
        assert r.status_code == 422, bad


def test_signing_in_is_required():
    c = client()
    assert c.get(f"{A}/notifications").status_code == 401
    assert c.patch(f"{A}/notifications/{uuid4()}/read").status_code == 401
    assert c.post(f"{A}/notifications/read-all").status_code == 401


@pytest.mark.parametrize("change", ["renew", "archive", "give", "hand over"])
def test_reminders_that_no_longer_matter_are_read(org, change):
    staff_h, mid = member(str(org.id), "staff", [org.here])
    item = org.item(person=_user_id(staff_h))
    org.item(title="Lift permit", person=org.me if change == "hand over" else _user_id(staff_h))
    org.plan(before(7))
    if change == "renew":
        org.post(f"/items/{item}/renew", new_expiry_date="2032-06-30")
    elif change == "archive":
        org.post(f"/items/{item}/archive")
    elif change == "give":
        assert edit(org.h, item, responsible_user_id=org.me).status_code == 200
    else:
        members = client().get(f"{A}/org/members", headers=org.h).json()
        me = next(m["id"] for m in members if m["user_id"] == org.me)
        org.post(
            f"/org/members/{mid}/reassign", assignments=[{"location_id": org.here, "member_id": me}]
        )
    unread = [
        n["message"].split(" at ")[0]
        for headers in (staff_h, org.h)
        for n in inbox(headers)["data"]
        if n["read_at"] is None
    ]
    assert unread == ["“Lift permit”"]


def test_other_changes_leave_them_unread(org):
    item = org.item()
    org.plan(before(7))
    assert edit(org.h, item, notes="Called the council").status_code == 200
    assert inbox(org.h)["unread_count"] == 1


def test_planning_uses_the_date_at_the_location(org):
    r = client().patch(
        f"{A}/locations/{org.here}", headers=org.h, json={"timezone": "Pacific/Kiritimati"}
    )
    assert r.status_code == 200, r.text
    org.item()
    org.plan(datetime(2031, 6, 30, 19, tzinfo=UTC) + timedelta(minutes=1))  # 1 July, 09:01 there
    assert messages(org.h) == ["“Fire permit” at Main Clinic expired on 30 June 2031."]
