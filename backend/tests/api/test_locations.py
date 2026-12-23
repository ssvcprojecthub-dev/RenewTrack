"""Locations, and who is assigned to them, through the real API (US-04, RT-167)."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from app.db.session import SystemSessionLocal
from app.models import Organization
from tests.api.test_access_rules import A, _no_throttle, client, loc, member, owner

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db


def create(h, **body):
    return client().post(f"{A}/locations", headers=h, json={"name": "Main Clinic", **body})


def update(h, location_id, **body):
    return client().patch(f"{A}/locations/{location_id}", headers=h, json=body)


def assign(h, member_id, *location_ids):
    return client().patch(
        f"{A}/org/members/{member_id}", headers=h, json={"location_ids": list(location_ids)}
    )


def names(h):
    return [row["name"] for row in client().get(f"{A}/locations", headers=h).json()]


def audit_entries(h, action):
    rows = client().get(f"{A}/audit", headers=h).json()["data"]
    return [row for row in rows if row["action"] == action]


def test_create_edit_and_delete():
    h, _ = owner()
    r = create(h, address="1 High Street", timezone="Asia/Calcutta")
    assert r.status_code == 201, r.text
    made = r.json()
    assert (made["address"], made["timezone"]) == ("1 High Street", "Asia/Kolkata")

    r = update(h, made["id"], name="North Clinic", timezone="Europe/London")
    assert r.status_code == 200, r.text
    assert (r.json()["name"], r.json()["timezone"]) == ("North Clinic", "Europe/London")
    assert r.json()["address"] == "1 High Street"  # not sent, so not changed
    changes = audit_entries(h, "location.updated")[0]["changes"]
    assert set(changes) == {"name", "timezone"}

    assert client().delete(f"{A}/locations/{made['id']}", headers=h).status_code == 204
    assert names(h) == []
    assert update(h, made["id"], name="Gone").status_code == 404


@pytest.mark.parametrize("empty", [None, "", "   "])
def test_the_address_can_be_cleared(empty):
    h, _ = owner()
    lid = create(h, address="1 High Street").json()["id"]
    r = update(h, lid, address=empty)
    assert r.status_code == 200, r.text
    assert r.json()["address"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "A"},
        {"name": "   "},
        {"name": "x" * 201},
        {"address": "x" * 501},
        {"timezone": "Mars/Base"},
        {"timezone": ""},
        {"timezone": "../etc/passwd"},
    ],
)
def test_invalid_details_are_refused(bad):
    h, _ = owner()
    assert create(h, **bad).status_code == 422
    lid = loc(h, "Here")
    assert update(h, lid, **bad).status_code == 422
    assert names(h) == ["Here"]


def test_the_free_plan_allows_one_location():
    h, user = owner()
    with SystemSessionLocal() as s, s.begin():
        org = s.get(Organization, UUID(user["organization_id"]))
        assert org is not None
        org.plan = "free"
    first = create(h)
    assert first.status_code == 201
    r = create(h, name="Second")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "PLAN_LIMIT_LOCATIONS")
    assert r.json()["error"]["message"] == (
        "Your plan allows 1 location. Upgrade your plan to add more."
    )
    # The existing location still works, and deleting it makes room.
    assert update(h, first.json()["id"], name="Renamed").status_code == 200
    client().delete(f"{A}/locations/{first.json()['id']}", headers=h)
    assert create(h, name="Second").status_code == 201


def test_only_owners_and_admins_manage_locations():
    h, user = owner()
    here, _there = loc(h, "Here"), loc(h, "There")
    ah, _ = member(user["organization_id"], "admin")
    assert create(ah, name="By admin").status_code == 201
    assert update(ah, here, name="Here").status_code == 200
    for role in ("manager", "staff", "viewer"):
        mh, _ = member(user["organization_id"], role, [here])
        assert names(mh) == ["Here"]
        assert create(mh).status_code == 403
        assert update(mh, here, name="Taken over").status_code == 403
        assert client().delete(f"{A}/locations/{here}", headers=mh).status_code == 403
    assert client().get(f"{A}/locations").status_code == 401


def test_other_organizations_locations_do_not_exist():
    h, _ = owner()
    other, _ = owner()
    theirs = loc(other, "Theirs")
    assert update(h, theirs, name="Mine").status_code == 404
    assert client().delete(f"{A}/locations/{theirs}", headers=h).status_code == 404
    assert names(other) == ["Theirs"]


def test_reassigning_someone_changes_what_they_see_at_once():
    h, user = owner()
    here, there = loc(h, "Here"), loc(h, "There")
    mh, mid = member(user["organization_id"], "staff", [here])
    r = assign(h, mid, there)
    assert r.status_code == 200, r.text
    assert r.json()["location_ids"] == [there]
    assert names(mh) == ["There"]
    assert audit_entries(h, "member.updated")[0]["changes"] == {
        "location_ids": {"from": [here], "to": [there]}
    }

    assert assign(h, mid, here, there, here).status_code == 200  # repeats do no harm
    assert names(mh) == ["Here", "There"]
    assert assign(h, mid, str(uuid4())).status_code == 404
    assert names(mh) == ["Here", "There"]


def test_who_may_assign_people():
    h, user = owner()
    here = loc(h, "Here")
    ah, admin_id = member(user["organization_id"], "admin")
    mh, manager_id = member(user["organization_id"], "manager")
    _, staff_id = member(user["organization_id"], "staff")
    assert assign(ah, staff_id, here).status_code == 200
    assert assign(ah, admin_id, here).status_code == 403
    assert assign(mh, staff_id, here).status_code == 403
    assert assign(mh, manager_id, here).status_code == 403
