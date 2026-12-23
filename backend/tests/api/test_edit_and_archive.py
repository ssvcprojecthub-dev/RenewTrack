"""Editing, archiving and unarchiving items through the real API (US-07, RT-193)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.db.session import SystemSessionLocal
from app.models import ComplianceItem, Organization, ReminderLog
from tests.api.test_access_rules import A, _no_throttle, client, loc, member, owner
from tests.api.test_items import body, create, edit, error
from tests.api.test_role_views import _user_id

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db


@pytest.fixture
def org():
    h, user = owner()
    return h, user["organization_id"], loc(h, "Here"), user["id"]


def act(h, item_id, action, **data):
    return client().post(f"{A}/items/{item_id}/{action}", headers=h, json=data or None)


def titles(h, query=""):
    r = client().get(f"{A}/items?{query}", headers=h).json()
    assert r["meta"]["total"] == len(r["data"])
    return sorted(i["title"] for i in r["data"])


def log(h, item_id):
    return client().get(f"{A}/audit?item_id={item_id}", headers=h).json()["data"]


# Editing


def test_every_edit_is_audited_with_before_and_after(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, cost="10.00", tags=["a"])).json()["id"]
    changes = {
        "title": "New title",
        "cycle_type": "custom",
        "cycle_custom_days": 45,
        "issuing_authority": "City",
        "reference_number": "F-1",
        "cost": "12.50",
        "notes": "Ask Ravi",
        "tags": ["b"],
    }
    assert edit(h, item, **changes).status_code == 200
    entry = log(h, item)[0]
    assert (entry["action"], entry["actor_user_id"]) == ("item.updated", me)
    assert {k: v["to"] for k, v in entry["changes"].items()} == changes
    assert entry["changes"]["cost"]["from"] == "10.00"


def test_saving_without_changes_is_not_an_edit(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, cost="10.00")).json()["id"]
    assert edit(h, item, title="Fire permit", cost="10.00").status_code == 200
    assert [e["action"] for e in log(h, item)] == ["item.created"]


def test_only_sent_fields_change(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, notes="Keep", reference_number="F-1")).json()
    seen = edit(h, item["id"], reference_number=None).json()
    assert (seen["reference_number"], seen["notes"], seen["title"]) == (None, "Keep", "Fire permit")


@pytest.mark.parametrize(
    "changes",
    [{"title": None}, {"location_id": str(uuid4())}, {"expiry_date": "2098-01-01"}],
)
def test_what_an_edit_cannot_change(org, changes):
    """The expiry date changes by renewing, so that the history stays right."""
    h, _, here, me = org
    item = create(h, body(h, here, me)).json()["id"]
    assert edit(h, item, **changes).status_code == 422


def test_staff_cannot_give_their_items_to_someone_else(org):
    h, org_id, here, me = org
    sh, _ = member(org_id, "staff", [here])
    item = create(sh, body(h, here, _user_id(sh))).json()["id"]
    assert edit(sh, item, responsible_user_id=me).status_code == 403
    assert edit(sh, item, title="Still mine").status_code == 200
    assert edit(h, item, responsible_user_id=me).status_code == 200


# Archiving


def test_archived_items_leave_the_lists_and_come_back(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, title="Old permit")).json()["id"]
    create(h, body(h, here, me, title="Current permit"))
    r = act(h, item, "archive")
    assert (r.status_code, r.json()["status"], r.json()["archived"]) == (200, "archived", True)
    assert r.json()["archived_at"]

    assert titles(h) == ["Current permit"]
    assert titles(h, "include_archived=true") == ["Current permit", "Old permit"]
    assert titles(h, "status=archived") == ["Old permit"]
    calendar = client().get(f"{A}/calendar?month=2099-01", headers=h).json()
    assert [i["title"] for d in calendar["days"] for i in d["items"]] == ["Current permit"]
    counts = client().get(f"{A}/dashboard/summary", headers=h).json()
    assert '"archived":1' in str(counts).replace("'", '"').replace(" ", "")
    assert client().get(f"{A}/items/{item}/history", headers=h).status_code == 200

    r = act(h, item, "unarchive").json()
    assert (r["status"], r["archived"], r["archived_at"]) == ("healthy", False, None)
    assert titles(h) == ["Current permit", "Old permit"]


def test_archiving_twice_is_one_change(org):
    h, _, here, me = org
    item = create(h, body(h, here, me)).json()["id"]
    first = act(h, item, "archive").json()["archived_at"]
    assert act(h, item, "archive").json()["archived_at"] == first
    for _ in range(2):
        assert act(h, item, "unarchive").status_code == 200
    assert [e["action"] for e in log(h, item)] == [
        "item.unarchived",
        "item.archived",
        "item.created",
    ]


def test_the_archive_can_be_paged(org):
    h, _, here, me = org
    for _ in range(3):
        act(h, create(h, body(h, here, me)).json()["id"], "archive")
    r = client().get(f"{A}/items?status=archived&page_size=2&page=2", headers=h).json()
    assert (len(r["data"]), r["meta"]["total"]) == (1, 3)


def test_archived_items_cannot_be_renewed(org):
    h, _, here, me = org
    item = create(h, body(h, here, me)).json()["id"]
    act(h, item, "archive")
    refused = (422, "Archived items can't be renewed. Unarchive it first.")
    assert error(act(h, item, "renew", new_expiry_date="2100-01-01")) == refused
    act(h, item, "unarchive")
    assert act(h, item, "renew", new_expiry_date="2100-01-01").status_code == 200


def test_archiving_cancels_reminders_that_were_not_sent(org):
    h, org_id, here, me = org
    item, other = (create(h, body(h, here, me)).json()["id"] for _ in range(2))
    with SystemSessionLocal() as s, s.begin():
        for item_id, offset, status in (
            (item, 7, "pending"),
            (item, 30, "sent"),
            (other, 7, "pending"),
        ):
            s.add(
                ReminderLog(
                    organization_id=UUID(org_id),
                    item_id=UUID(item_id),
                    cycle_id=s.get(ComplianceItem, UUID(item_id)).current_cycle_id,
                    kind="reminder",
                    offset_days=offset,
                    channel="email",
                    recipient_user_id=UUID(me),
                    scheduled_for=datetime.now(UTC),
                    status=status,
                )
            )
    act(h, item, "archive")
    with SystemSessionLocal() as s:
        rows = s.scalars(select(ReminderLog).where(ReminderLog.organization_id == UUID(org_id)))
        seen = {(str(r.item_id), r.offset_days): r.status for r in rows}
    assert seen == {(item, 7): "cancelled", (item, 30): "sent", (other, 7): "pending"}


def test_unarchiving_respects_the_plan(org):
    h, org_id, here, me = org
    with SystemSessionLocal() as s, s.begin():
        s.get(Organization, UUID(org_id)).plan = "free"
    data = body(h, here, me)
    item = create(h, data).json()["id"]
    act(h, item, "archive")
    for _ in range(10):
        assert create(h, data).status_code == 201
    r = act(h, item, "unarchive")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "PLAN_LIMIT_ITEMS")
    assert titles(h, "status=archived") == ["Fire permit"]


@pytest.mark.parametrize("action", ["archive", "unarchive", "edit"])
def test_who_may_edit_and_archive(org, action):
    h, org_id, here, me = org
    there = loc(h, "There")

    def attempt(headers, item_id):
        r = edit(headers, item_id, notes="x") if action == "edit" else act(headers, item_id, action)
        return r.status_code

    got = {}
    for role in ("admin", "manager", "staff", "viewer"):
        mh, _ = member(org_id, role, [here])
        mine = me if role == "viewer" else _user_id(mh)
        own = create(h, body(h, here, mine)).json()["id"]
        others = create(h, body(h, here, me)).json()["id"]
        elsewhere = create(h, body(h, there, me)).json()["id"]
        got[role] = [attempt(mh, i) for i in (own, others, elsewhere)]
    assert got == {
        "admin": [200, 200, 200],
        "manager": [200, 200, 404],
        "staff": [200, 403, 404],
        "viewer": [403, 403, 403],
    }
    assert attempt(owner()[0], own) == 404  # another organization
    assert attempt({}, own) == 401
