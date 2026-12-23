"""Who hears about overdue items, and saying that you work on one (US-23, RT-304, RT-305)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.db.session import SystemSessionLocal
from app.models import ComplianceItem, ItemCycle, Membership, ReminderLog, User
from tests.api.test_access_rules import A, _no_throttle, client, loc, member
from tests.api.test_items import edit
from tests.api.test_notifications import inbox
from tests.api.test_reminder_engine import Mailer, Org, before
from tests.api.test_role_views import _user_id

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db


@pytest.fixture
def org():
    """An owner, a manager and a staff member, who is responsible for an item."""
    o = Org()
    o.manager = person(o, "manager", o.here)
    o.staff = person(o, "staff", o.here)
    o.fire = o.item(person=o.staff.id)
    return o


def person(org, role, *locations):
    headers, mid = member(str(org.id), role, list(locations))
    return SimpleNamespace(h=headers, mid=mid, id=_user_id(headers))


def change(model, id_, **values):
    with SystemSessionLocal() as s, s.begin():
        row = s.get(model, UUID(str(id_)))
        for field, value in values.items():
            setattr(row, field, value)


def escalated(org, channel="email"):
    """Who heard of it, and how many days after the expiry date."""
    return {
        (r.kind.removeprefix("escalation_"), str(r.recipient_user_id), -r.offset_days)
        for r in org.rows(channel)
        if r.kind != "reminder"
    }


def acknowledge(headers, item):
    return client().post(f"{A}/items/{item}/acknowledge", headers=headers)


def acknowledged(item, *, days):
    """As if someone did so that many days after the expiry date."""
    with SystemSessionLocal() as s:
        cycle, user = (
            s.get_one(ComplianceItem, UUID(item)).current_cycle_id,
            s.get_one(ComplianceItem, UUID(item)).responsible_user_id,
        )
    change(ItemCycle, cycle, acknowledged_at=before(-days, 12), acknowledged_by=user)


def overdue(org, **changes):
    """An item that has expired today, by the real clock."""
    return org.item(datetime.now(UTC).date() - timedelta(days=3), **changes)


# Who and when


def test_the_manager_hears_after_a_day_and_the_owner_after_a_week(org):
    org.plan(before(0))
    assert escalated(org) == set()
    org.plan(before(-1))
    assert escalated(org) == {("manager", org.manager.id, 1)}
    org.plan(before(-6))
    assert escalated(org) == {("manager", org.manager.id, 1)}
    for days in (7, 8, 30):
        org.plan(before(-days))
    both = {("manager", org.manager.id, 1), ("owner", org.me, 7)}
    assert escalated(org) == escalated(org, "in_app") == both


def test_the_number_of_days_can_be_set(org):
    special = org.item(person=org.staff.id)
    c = client()
    c.patch(f"{A}/settings/reminders", headers=org.h, json={"escalate_owner_after_days": 2})
    c.patch(
        f"{A}/items/{special}/reminder-rule", headers=org.h, json={"escalate_owner_after_days": 4}
    )
    org.plan(before(-2))
    assert ("owner", org.me, 2) in escalated(org) and ("owner", org.me, 4) not in escalated(org)
    org.plan(before(-4))
    assert ("owner", org.me, 4) in escalated(org)


def test_changing_the_number_of_days_does_not_escalate_twice(org):
    org.plan(before(-7))
    client().patch(f"{A}/settings/reminders", headers=org.h, json={"escalate_owner_after_days": 9})
    org.plan(before(-9))
    assert escalated(org) == {("manager", org.manager.id, 1), ("owner", org.me, 7)}


def test_the_manager_chosen_for_the_location_comes_first(org):
    boss = person(org, "admin")
    r = client().patch(
        f"{A}/locations/{org.here}", headers=org.h, json={"manager_membership_id": boss.mid}
    )
    assert r.status_code == 200, r.text
    org.plan(before(-1))
    assert escalated(org) == {("manager", boss.id, 1)}
    # Someone else takes over once that person has left.
    change(Membership, boss.mid, status="deactivated")
    org.plan(before(-2))
    assert ("manager", org.manager.id, 1) in escalated(org)


def test_only_managers_of_this_location_hear(org):
    there = loc(org.h, "East Branch")
    person(org, "manager", there)
    change(Membership, org.manager.mid, status="deactivated")
    org.plan(before(-1))
    assert escalated(org) == set()  # nobody manages it
    org.plan(before(-7))
    assert escalated(org) == {("owner", org.me, 7)}


def test_a_chosen_manager_who_cannot_open_the_item_is_passed_over(org):
    elsewhere = person(org, "staff", loc(org.h, "East Branch"))
    client().patch(
        f"{A}/locations/{org.here}", headers=org.h, json={"manager_membership_id": elsewhere.mid}
    )
    org.plan(before(-1))
    assert escalated(org) == {("manager", org.manager.id, 1)}


def test_deactivated_owners_do_not_hear(org):
    other = person(org, "owner")
    change(Membership, other.mid, status="deactivated")
    org.plan(before(-7))
    assert ("owner", org.me, 7) in escalated(org)
    assert other.id not in {who for _, who, _ in escalated(org)}


def test_nobody_is_told_twice_about_their_own_item(org):
    client().post(f"{A}/items/{org.fire}/archive", headers=org.h)
    org.item(person=org.manager.id)
    org.item()  # the owner's own
    org.plan(before(-7))
    assert escalated(org) == {("manager", org.manager.id, 1), ("owner", org.me, 7)}
    # The owner hears of the manager's item, and the manager of the owner's.
    assert len([r for r in org.rows() if r.kind != "reminder"]) == 2


def test_owners_get_only_the_reminders_when_the_responsible_person_has_left(org):
    change(Membership, org.staff.mid, status="deactivated")
    org.plan(before(-7))
    assert escalated(org) == {("manager", org.manager.id, 1)}
    assert {str(r.recipient_user_id) for r in org.rows() if r.kind == "reminder"} == {org.me}


def test_escalations_cannot_be_turned_off(org):
    for who in (org.manager.id, org.me):
        change(User, who, email_opt_out_noncritical=True)
    org.plan(before(-7))
    assert len(escalated(org)) == 2


# What they get


def mails(org, *days):
    mailer = Mailer()
    for d in days:
        for id_ in org.plan(before(-d)):
            org.send(id_, mailer, before(-d))
    return [m for m in mailer.mails if m.subject.startswith("Not renewed")]


def test_what_the_emails_say(org):
    acknowledged(org.fire, days=2)
    to_manager, to_owner = mails(org, 1, 9)
    assert to_manager.subject == "Not renewed: Fire permit expired yesterday"
    assert to_owner.subject == "Not renewed: Fire permit expired 9 days ago"
    for part in ("Main Clinic", "30 June 2031", "Responsible person: Mem Ber", org.fire):
        assert part in to_manager.text and part in to_owner.html, part
    assert "a manager of Main Clinic" in to_manager.text
    assert "an owner of Org X" in to_owner.text
    assert "Mem Ber said on 2 July 2031 that they are working on it." in to_owner.text


def test_what_the_notification_says(org):
    org.plan(before(-1))
    (note,) = inbox(org.manager.h)["data"]
    assert (note["kind"], note["item_id"]) == ("escalation", org.fire)
    assert note["message"] == (
        "“Fire permit” at Main Clinic expired on 30 June 2031. Responsible person: Mem Ber."
    )


# When it no longer applies


@pytest.mark.parametrize("change_", ["renew", "archive"])
def test_a_planned_escalation_is_dropped(org, change_):
    org.plan(before(-7))
    if change_ == "renew":
        org.post(f"/items/{org.fire}/renew", new_expiry_date="2032-06-30")
    else:
        org.post(f"/items/{org.fire}/archive")
    assert {r.status for r in org.rows()} == {"cancelled"}
    ids = [r.id for r in org.rows()]
    for id_ in ids:  # even if the planner read the item just before
        change(ReminderLog, id_, status="pending")
    mailer = Mailer()
    for id_ in ids:
        org.send(id_, mailer)
    assert mailer.mails == [] and org.plan(before(-8)) == []
    assert inbox(org.h)["unread_count"] == inbox(org.manager.h)["unread_count"] == 0


def test_handing_the_item_over_keeps_the_escalation_unread(org):
    org.plan(before(-1))
    assert edit(org.h, org.fire, responsible_user_id=org.me).status_code == 200
    assert inbox(org.staff.h)["unread_count"] == 0
    assert inbox(org.manager.h)["unread_count"] == 1


def test_a_renewal_starts_again(org):
    org.plan(before(-7))
    org.post(f"/items/{org.fire}/renew", new_expiry_date="2032-06-30")
    org.plan(datetime(2032, 7, 1, 9, tzinfo=UTC))
    assert len([r for r in org.rows() if r.kind == "escalation_manager"]) == 2


# Acknowledging


def test_acknowledging_gives_a_few_more_days(org):
    acknowledged(org.fire, days=5)
    org.plan(before(-11))
    assert escalated(org) == {("manager", org.manager.id, 1)}
    org.plan(before(-12))
    assert ("owner", org.me, 12) in escalated(org)


def test_acknowledging_after_the_owner_heard_does_not_repeat_it(org):
    org.plan(before(-7))
    acknowledged(org.fire, days=8)
    org.plan(before(-15))
    assert ("owner", org.me, 7) in escalated(org) and len(escalated(org)) == 2


def test_only_the_first_acknowledgement_counts(org):
    item = overdue(org, person=org.staff.id)
    first = acknowledge(org.staff.h, item)
    assert first.status_code == 200, first.text
    assert first.json()["acknowledged_at"] and first.json()["acknowledged_by_name"] == "Mem Ber"
    second = acknowledge(org.h, item).json()
    for field in ("acknowledged_at", "acknowledged_by_name"):
        assert second[field] == first.json()[field]
    log = client().get(f"{A}/audit", headers=org.h, params={"item_id": item}).json()["data"]
    assert [e["action"] for e in log].count("item.acknowledged") == 1
    # The next cycle starts without one.
    later = str(datetime.now(UTC).date() + timedelta(days=300))
    org.post(f"/items/{item}/renew", new_expiry_date=later)
    seen = client().get(f"{A}/items/{item}", headers=org.h).json()
    assert (seen["acknowledged_at"], seen["acknowledged_by_name"]) == (None, None)


def test_only_overdue_items_can_be_acknowledged(org):
    assert acknowledge(org.h, org.fire).status_code == 422
    today = org.item(datetime.now(UTC).date())
    assert acknowledge(org.h, today).status_code == 422
    archived = overdue(org)
    org.post(f"/items/{archived}/archive")
    assert acknowledge(org.h, archived).status_code == 422


def test_who_may_acknowledge(org):
    item = overdue(org)  # the owner's
    assert acknowledge(person(org, "viewer", org.here).h, item).status_code == 403
    assert acknowledge(org.staff.h, item).status_code == 403
    outsider = person(org, "manager", loc(org.h, "East Branch"))
    assert acknowledge(outsider.h, item).status_code == 404
    assert acknowledge(Org().h, item).status_code == 404
    assert acknowledge(org.h, uuid4()).status_code == 404
    assert client().post(f"{A}/items/{item}/acknowledge").status_code == 401
    assert acknowledge(org.manager.h, item).status_code == 200
