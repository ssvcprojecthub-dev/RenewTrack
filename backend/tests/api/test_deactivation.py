"""Deactivating people and handing over their items, through the real API (US-05, RT-174)."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from app.db.session import SystemSessionLocal
from app.models import Organization
from tests.accounts import register_and_login
from tests.api.test_access_rules import PW, A, _no_throttle, client, loc, member, owner
from tests.api.test_role_views import _item, _user_id

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db


def set_status(h, member_id, status):
    return client().patch(f"{A}/org/members/{member_id}", headers=h, json={"status": status})


def load(h, member_id):
    r = client().get(f"{A}/org/members/{member_id}/items", headers=h)
    assert r.status_code == 200, r.text
    return {row["location_name"]: row["items"] for row in r.json()}


def reassign(h, member_id, *pairs):
    body = {"assignments": [{"location_id": lid, "member_id": mid} for lid, mid in pairs]}
    return client().post(f"{A}/org/members/{member_id}/reassign", headers=h, json=body)


def responsible(h, item_id):
    return client().get(f"{A}/items/{item_id}", headers=h).json()["responsible_user_id"]


def test_deactivation_ends_every_session_and_can_be_undone():
    h, user = owner()
    _, mid = member(user["organization_id"], "staff")
    members = client().get(f"{A}/org/members", headers=h).json()
    email = next(m["email"] for m in members if m["id"] == mid)
    theirs = client()
    login = theirs.post(f"{A}/auth/login", json={"email": email, "password": PW})
    mh = {"Authorization": "Bearer " + login.json()["access_token"]}
    assert theirs.get(f"{A}/org/me", headers=mh).status_code == 200

    assert set_status(h, mid, "deactivated").json()["status"] == "deactivated"
    assert theirs.get(f"{A}/org/me", headers=mh).status_code == 401
    assert theirs.post(f"{A}/auth/refresh").status_code == 401
    r = client().post(f"{A}/auth/login", json={"email": email, "password": PW})
    assert (r.status_code, r.json()["error"]["message"]) == (401, _wrong_password_message())

    assert set_status(h, mid, "active").status_code == 200
    assert theirs.post(f"{A}/auth/refresh").status_code == 401  # old sessions stay closed
    r = client().post(f"{A}/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200


def _wrong_password_message():
    r = client().post(f"{A}/auth/login", json={"email": "nobody@example.com", "password": "x"})
    return r.json()["error"]["message"]


def test_items_stay_and_can_be_handed_over_per_location():
    h, user = owner()
    org = user["organization_id"]
    here, there = loc(h, "Here"), loc(h, "There")
    lh, leaver = member(org, "staff", [here, there])
    sh, colleague = member(org, "staff", [here])
    _, manager = member(org, "manager", [there])
    leaver_user = _user_id(lh)
    a, b = (_item(h, here, leaver_user, t) for t in ("A one", "B two"))
    c = _item(h, there, leaver_user, "C three")
    old = _item(h, here, leaver_user, "Old one")
    client().post(f"{A}/items/{old}/archive", headers=h)
    mine = _item(h, here, _user_id(h), "Mine")

    assert set_status(h, leaver, "deactivated").status_code == 200
    assert load(h, leaver) == {"Here": 2, "There": 1}
    assert responsible(h, a) == leaver_user

    r = reassign(h, leaver, (here, colleague))
    assert (r.status_code, r.json()) == (200, {"reassigned": 2})
    assert {responsible(h, a), responsible(h, b)} == {_user_id(sh)}
    assert responsible(h, c) == leaver_user  # another location: not chosen yet
    assert responsible(h, old) == leaver_user  # archived: kept as a record
    assert responsible(h, mine) == _user_id(h)
    assert load(h, leaver) == {"There": 1}
    # The new person can now work on it.
    r = client().patch(f"{A}/items/{a}", headers=sh, json={"notes": "mine now"})
    assert r.status_code == 200, r.text

    assert reassign(h, leaver, (there, manager)).json() == {"reassigned": 1}
    assert reassign(h, leaver, (there, manager)).json() == {"reassigned": 0}
    assert load(h, leaver) == {}
    log = client().get(f"{A}/audit?page_size=100", headers=h).json()["data"]
    moved = [e for e in log if "responsible_user_id" in (e["changes"] or {})]
    assert {e["entity_id"] for e in moved} == {a, b, c}


def test_only_people_who_can_look_after_an_item_may_take_it_over():
    h, user = owner()
    org = user["organization_id"]
    here, there = loc(h, "Here"), loc(h, "There")
    lh, leaver = member(org, "staff", [here])
    item = _item(h, here, _user_id(lh), "Licence")
    _, elsewhere = member(org, "staff", [there])
    _, viewer = member(org, "viewer", [here])
    _, gone = member(org, "manager", [here])
    set_status(h, gone, "deactivated")
    for person in (elsewhere, viewer, gone, leaver):
        r = reassign(h, leaver, (here, person))
        assert r.status_code == 422, r.text
        assert r.json()["error"]["message"] == "Mem Ber cannot take over items at Here."
    assert reassign(h, leaver, (here, str(uuid4()))).status_code == 404
    assert reassign(h, leaver, (str(uuid4()), viewer)).status_code == 404
    assert reassign(h, leaver).status_code == 422
    # One bad choice moves nothing.
    _, fine = member(org, "admin")
    assert reassign(h, leaver, (here, fine), (there, viewer)).status_code == 422
    assert load(h, leaver) == {"Here": 1}
    assert responsible(h, item) == _user_id(lh)


def test_who_may_hand_items_over():
    h, user = owner()
    org = user["organization_id"]
    here = loc(h, "Here")
    _, staff = member(org, "staff", [here])
    ah, admin = member(org, "admin")
    assert reassign(ah, staff, (here, admin)).status_code == 200
    assert reassign(ah, admin, (here, staff)).status_code == 403
    for role in ("manager", "staff", "viewer"):
        mh, _ = member(org, role, [here])
        assert client().get(f"{A}/org/members/{staff}/items", headers=mh).status_code == 403
        assert reassign(mh, staff, (here, admin)).status_code == 403
        assert set_status(mh, staff, "deactivated").status_code == 403
    assert client().get(f"{A}/org/members/{staff}/items").status_code == 401


def test_an_item_can_be_edited_while_its_person_is_deactivated():
    h, user = owner()
    here = loc(h, "Here")
    lh, leaver = member(user["organization_id"], "staff", [here])
    leaver_user = _user_id(lh)
    item, other = (_item(h, here, leaver_user, "Licence"), _item(h, here, _user_id(h), "Other"))
    set_status(h, leaver, "deactivated")
    body = {"title": "Licence 2", "responsible_user_id": leaver_user}  # as the form sends it
    assert client().patch(f"{A}/items/{item}", headers=h, json=body).status_code == 200
    # But nothing new can be given to them.
    assert client().patch(f"{A}/items/{other}", headers=h, json=body).status_code == 404


def test_reactivating_counts_towards_the_free_plans_user_limit():
    r = register_and_login(
        client(),
        organization_name="Free Org",
        name="Free Owner",
        email=f"f-{uuid4().hex[:10]}@example.com",
        password=PW,
        timezone="UTC",
    )
    h = {"Authorization": "Bearer " + r.json()["access_token"]}
    org = r.json()["user"]["organization_id"]
    with SystemSessionLocal() as s:
        row = s.get(Organization, UUID(org))
        assert row is not None and row.plan == "free"
    _, first = member(org, "staff")
    set_status(h, first, "deactivated")
    member(org, "staff")
    _, third = member(org, "staff")
    r = set_status(h, first, "active")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "PLAN_LIMIT_USERS")
    assert set_status(h, third, "active").status_code == 200  # already active: nothing to add
    set_status(h, third, "deactivated")
    assert set_status(h, first, "active").status_code == 200
