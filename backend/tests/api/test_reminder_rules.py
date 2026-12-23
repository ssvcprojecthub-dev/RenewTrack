"""Reminder schedules through the real API (US-20, RT-282)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.session import SystemSessionLocal
from app.models import ReminderRule
from tests.api.test_access_rules import A, _no_throttle, client, loc, member, owner
from tests.api.test_items import body, create
from tests.api.test_role_views import _user_id

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db

STANDARD = {
    "offsets_days": [90, 60, 30, 14, 7, 1],
    "overdue_repeat_days": 3,
    "escalate_owner_after_days": 7,
}
ORG = "/settings/reminders"


def call(h, method, path, **json):
    return client().request(method, f"{A}{path}", headers=h, json=json or None)


def rule_of(item):
    return f"/items/{item}/reminder-rule"


@pytest.fixture
def org():
    h, user = owner()
    here = loc(h, "Here")
    item = create(h, body(h, here, user["id"])).json()["id"]
    return h, user["organization_id"], here, user["id"], item


def test_the_default_schedule_can_be_changed_in_part(org):
    h, *_ = org
    assert call(h, "GET", ORG).json() == STANDARD
    r = call(h, "PATCH", ORG, offsets_days=[7, 45, 7])
    assert r.json() == {**STANDARD, "offsets_days": [45, 7]}
    call(h, "PATCH", ORG, overdue_repeat_days=1)
    expected = {**STANDARD, "offsets_days": [45, 7], "overdue_repeat_days": 1}
    assert call(h, "GET", ORG).json() == expected
    call(h, "PATCH", ORG, overdue_repeat_days=1)  # changes nothing, so not logged
    log = call(h, "GET", "/audit?action=settings.reminders_updated").json()["data"]
    assert [e["changes"] for e in log] == [
        {"overdue_repeat_days": {"from": 3, "to": 1}},
        {"offsets_days": {"from": STANDARD["offsets_days"], "to": [45, 7]}},
    ]


@pytest.mark.parametrize(
    "bad",
    [
        {"offsets_days": []},
        {"offsets_days": [0]},
        {"offsets_days": [30, -1]},
        {"offsets_days": [366]},
        {"offsets_days": list(range(1, 12))},
        {"offsets_days": ["soon"]},
        {"overdue_repeat_days": 0},
        {"overdue_repeat_days": 31},
        {"escalate_owner_after_days": 0},
        {"escalate_owner_after_days": 61},
    ],
)
def test_unusable_schedules_are_refused(org, bad):
    h, *_, item = org
    for path in (ORG, rule_of(item)):
        assert call(h, "PATCH", path, **bad).status_code == 422
    assert call(h, "GET", ORG).json() == STANDARD
    assert call(h, "GET", rule_of(item)).json() == {**STANDARD, "custom": False}


def test_an_item_can_have_its_own_schedule(org):
    h, *_, item = org
    call(h, "PATCH", ORG, offsets_days=[45])
    assert call(h, "GET", rule_of(item)).json()["offsets_days"] == [45]

    # The rest is copied from the organization, and then stays as it is.
    r = call(h, "PATCH", rule_of(item), overdue_repeat_days=5)
    mine = {**STANDARD, "offsets_days": [45], "overdue_repeat_days": 5, "custom": True}
    assert (r.status_code, r.json()) == (200, mine)
    call(h, "PATCH", ORG, offsets_days=[20])
    assert call(h, "GET", rule_of(item)).json() == mine

    for _ in range(2):  # resetting twice is fine
        r = call(h, "DELETE", rule_of(item))
        assert r.json() == {**STANDARD, "offsets_days": [20], "custom": False}
    log = call(h, "GET", f"/audit?item_id={item}").json()["data"]
    assert [e["action"] for e in log] == ["item.reminders_updated"] * 2 + ["item.created"]
    assert log[0]["changes"] == {
        "offsets_days": {"from": [45], "to": [20]},
        "overdue_repeat_days": {"from": 5, "to": 3},
    }


def test_who_may_change_an_item_schedule(org):
    h, org_id, here, me, item = org
    there = loc(h, "There")
    elsewhere = create(h, body(h, there, me)).json()["id"]
    got = {}
    for role in ("admin", "manager", "staff", "viewer"):
        mh, _ = member(org_id, role, [here])
        mine = item
        if role != "viewer":
            mine = create(h, body(h, here, _user_id(mh))).json()["id"]
        got[role] = [
            call(
                mh, method, rule_of(i), **({"offsets_days": [5]} if method == "PATCH" else {})
            ).status_code
            for i in (mine, item, elsewhere)
            for method in ("GET", "PATCH", "DELETE")
        ]
        if role != "admin":
            assert call(mh, "PATCH", ORG, offsets_days=[5]).status_code == 403
    allowed, read_only, hidden = [200] * 3, [200, 403, 403], [404] * 3
    assert got["admin"] == allowed * 3
    assert got["manager"] == allowed * 2 + hidden
    assert got["staff"] == allowed + read_only + hidden
    assert got["viewer"][:3] == [200, 403, 403] and got["viewer"][6] == 404
    assert call({}, "GET", rule_of(item)).status_code == 401
    assert call(h, "PATCH", rule_of(uuid4()), offsets_days=[5]).status_code == 404


def test_saving_together_leaves_one_schedule(org):
    h, org_id, *_ = org
    with ThreadPoolExecutor(5) as pool:
        codes = pool.map(lambda n: call(h, "PATCH", ORG, offsets_days=[n]).status_code, range(1, 6))
    assert set(codes) == {200}
    with SystemSessionLocal() as s:
        rules = s.scalars(
            select(ReminderRule).where(ReminderRule.organization_id == UUID(org_id))
        ).all()
        assert len(rules) == 1
    with pytest.raises(IntegrityError), SystemSessionLocal() as s, s.begin():
        s.add(ReminderRule(organization_id=UUID(org_id), offsets_days=[1]))


def test_everyone_chooses_their_own_emails(org):
    h, org_id, here, *_ = org
    mh, _ = member(org_id, "viewer", [here])
    r = call(mh, "PATCH", "/org/me", email_opt_out_noncritical=True)
    assert (r.status_code, r.json()["email_opt_out_noncritical"]) == (200, True)
    assert call(mh, "GET", "/org/me").json()["email_opt_out_noncritical"] is True
    assert call(h, "GET", "/org/me").json()["email_opt_out_noncritical"] is False
    # Nothing else about the account can be changed here.
    r = call(mh, "PATCH", "/org/me", email_opt_out_noncritical=True, role="owner")
    assert r.json().get("role") != "owner"
    assert call(mh, "GET", "/org/me").json()["role"] == "viewer"
    assert call({}, "PATCH", "/org/me", email_opt_out_noncritical=True).status_code == 401
