"""US-26: the audit log, through the real API (RT-322)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.session import SessionLocal, SystemSessionLocal, bind_tenant
from app.models import AuditLog, Organization, User
from tests.api.test_access_rules import A, _no_throttle, client, loc, member, owner  # noqa: F401
from tests.api.test_role_views import _item

pytestmark = pytest.mark.db


def log(h, **params):
    r = client().get(f"{A}/audit", headers=h, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def actions(h, **params):
    return [e["action"] for e in log(h, page_size=100, **params)["data"]]


def call(h, method, path, status=200, **body):
    r = client().request(method, A + path, headers=h, json=body)
    assert r.status_code == status, r.text
    return r.json() if r.content else None


def email_of(user_id):
    with SystemSessionLocal() as s:
        user = s.get(User, UUID(user_id))
        assert user is not None
        return user.email


def test_items_from_first_to_last():
    h, u = owner()
    place = loc(h, "Main")
    item = _item(h, place, u["id"], "Permit")
    call(h, "PATCH", f"/items/{item}", title="Fire permit")
    call(h, "POST", f"/items/{item}/renew", new_expiry_date="2100-01-01")
    call(h, "POST", f"/items/{item}/archive")
    found = log(h, item_id=item)["data"]
    assert [e["action"] for e in found] == [
        "item.archived",
        "item.renewed",
        "item.updated",
        "item.created",
    ]
    for e in found:  # named as they are called now
        assert (e["item_id"], e["item_title"]) == (item, "Fire permit")
        assert (e["actor_user_id"], e["actor_name"]) == (u["id"], "Own Er")
    assert found[2]["changes"] == {"title": {"from": "Permit", "to": "Fire permit"}}
    assert found[1]["changes"]["expiry_date"] == {"from": "2099-01-01", "to": "2100-01-01"}


def test_roles_and_locations():
    h, u = owner()
    place = loc(h, "Main")
    _, mid = member(u["organization_id"], "staff", [place])
    call(h, "PATCH", f"/org/members/{mid}", role="manager")
    call(h, "PATCH", f"/locations/{place}", manager_membership_id=mid)
    call(h, "PATCH", f"/locations/{place}", name="Main")  # nothing new
    role, *_ = log(h, area="team")["data"]
    assert (role["action"], role["entity_name"]) == ("member.updated", "Mem Ber")
    assert role["changes"] == {"role": {"from": "staff", "to": "manager"}}
    places = log(h, area="locations")["data"]
    assert [e["action"] for e in places] == ["location.updated", "location.created"]
    assert places[0]["entity_name"] == "Main"
    assert places[0]["changes"] == {"manager_membership_id": {"from": None, "to": mid}}


def test_imported_items_have_a_first_entry():
    h, _ = owner()
    loc(h, "Main")
    csv_file = "title,category,expiry_date\nFire permit,Permits,2099-01-01\n"
    r = client().post(
        f"{A}/items/import", headers=h, files={"file": ("items.csv", csv_file, "text/csv")}
    )
    assert r.json()["rows_imported"] == 1, r.text
    item = client().get(f"{A}/items", headers=h).json()["data"][0]["id"]
    assert actions(h, item_id=item) == ["item.created"]
    assert set(actions(h, area="items")) == {"item.created", "items.imported"}


def test_sign_ins_and_a_lockout():
    h, u = owner()
    email = email_of(u["id"])
    for _ in range(6):
        client().post(f"{A}/auth/login", json={"email": email, "password": "Wrong-password-1"})
    locked, signed_in, *_ = log(h, area="sign_in")["data"]
    assert (locked["action"], locked["entity_name"]) == ("auth.locked", "Own Er")
    assert (locked["actor_user_id"], locked["actor_name"]) == (None, None)
    assert (signed_in["action"], signed_in["actor_name"]) == ("auth.login", "Own Er")


def test_filters_work_together():
    h, u = owner()
    place = loc(h, "Main")
    ah, _ = member(u["organization_id"], "admin")
    admin = client().get(f"{A}/org/me", headers=ah).json()["user_id"]
    _item(h, place, u["id"], "One")
    _item(ah, place, u["id"], "Two")
    assert [e["item_title"] for e in log(h, area="items")["data"]] == ["Two", "One"]
    assert [e["item_title"] for e in log(h, area="items", actor_user_id=admin)["data"]] == ["Two"]
    assert actions(h, area="documents", actor_user_id=admin) == []
    assert actions(h, action="item.created") == ["item.created"] * 2
    assert actions(h, action="item_created") == []  # the whole name, not a pattern
    assert actions(h, actor_user_id=str(uuid4())) == []


def test_days_follow_the_time_zone_of_the_organization():
    h, u = owner()
    org_id = UUID(u["organization_id"])
    # 23:30 on 10 March and 00:30 on 11 March in Kolkata, both 10 March in UTC
    times = [datetime(2020, 3, 10, 18, 0, tzinfo=UTC), datetime(2020, 3, 10, 19, 0, tzinfo=UTC)]
    with SystemSessionLocal() as s, s.begin():
        org = s.get(Organization, org_id)
        assert org is not None
        org.default_timezone = "Asia/Kolkata"
        for number, at in enumerate(times):
            s.add(
                AuditLog(
                    organization_id=org_id,
                    action=f"item.test_{number}",
                    entity_type="compliance_item",
                    created_at=at,
                )
            )
    assert actions(h, date_from="2020-03-10", date_to="2020-03-10") == ["item.test_0"]
    assert actions(h, date_from="2020-03-11", date_to="2020-03-11") == ["item.test_1"]
    assert actions(h, date_to="2020-03-11") == ["item.test_1", "item.test_0"]
    assert actions(h, date_to="2020-03-09") == []


def test_pages_hold_every_entry_once():
    h, _ = owner()
    for number in range(5):
        call(h, "POST", "/items/categories", 201, name=f"C{number}")
        loc(h, f"Place {number}")
    first, second = (log(h, area="locations", page=p, page_size=3) for p in (1, 2))
    assert (first["meta"]["total"], len(first["data"]), len(second["data"])) == (5, 3, 2)
    names = [e["entity_name"] for e in first["data"] + second["data"]]
    assert names == [f"Place {n}" for n in (4, 3, 2, 1, 0)]


@pytest.mark.parametrize(
    "params",
    [
        {"area": "everything"},
        {"actor_user_id": "me"},
        {"date_from": "yesterday"},
        {"date_from": "2027-02-01", "date_to": "2027-01-01"},
        {"date_to": "9999-12-31"},
        {"page": 0},
        {"page_size": 101},
        {"unknown": "x"},
    ],
)
def test_wrong_filters_are_refused(params):
    h, _ = owner()
    assert client().get(f"{A}/audit", headers=h, params=params).status_code == 422


@pytest.mark.parametrize(
    ("role", "status"),
    [("admin", 200), ("manager", 403), ("staff", 403), ("viewer", 403)],
)
def test_only_owners_and_admins_read_it(role, status):
    h, u = owner()
    mh, _ = member(u["organization_id"], role, [loc(h, "Main")])
    assert client().get(f"{A}/audit", headers=mh).status_code == status


def test_it_needs_a_sign_in():
    assert client().get(f"{A}/audit").status_code == 401


def test_other_organizations_stay_hidden():
    h, u = owner()
    item = _item(h, loc(h, "Main"), u["id"], "Secret permit")
    other, _ = owner()
    assert log(other, item_id=item)["meta"]["total"] == 0
    assert log(other, actor_user_id=u["id"])["meta"]["total"] == 0


def test_the_api_cannot_change_or_remove_entries():
    h, u = owner()
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert client().request(method, f"{A}/audit", headers=h, json={}).status_code == 405
        assert client().request(method, f"{A}/audit/1", headers=h, json={}).status_code == 404
    for sql in (
        "UPDATE audit_logs SET action = 'x'",
        "DELETE FROM audit_logs",
        "TRUNCATE audit_logs",
    ):
        with SessionLocal() as s, pytest.raises(DBAPIError):  # as the API
            bind_tenant(s, UUID(u["organization_id"]))
            s.execute(text(sql))
        if not sql.startswith("TRUNCATE"):
            with SystemSessionLocal() as s, pytest.raises(DBAPIError, match="append-only"):
                s.execute(text(sql))  # as the owner of the table
