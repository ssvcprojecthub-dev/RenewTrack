"""What each role can open and see, through the real API (security architecture, section 3)."""

from uuid import uuid4

import pytest

from tests.api.test_access_rules import A, client, loc, member, owner

pytestmark = pytest.mark.db

ALL = {"owner", "admin", "manager", "staff", "viewer"}
ADMINS = {"owner", "admin"}
# At least one request per page of the web app, and who may use it.
PAGES = [
    ("GET", "/org/me", None, ALL),
    ("GET", "/dashboard/summary", None, ALL),
    ("GET", "/items", None, ALL),
    ("GET", "/calendar?month=2027-01", None, ALL),
    ("GET", "/notifications", None, ALL),
    ("GET", "/org/invites", None, ADMINS),
    ("GET", "/audit", None, ADMINS),
    ("GET", "/items/export", None, ADMINS | {"manager"}),
    ("POST", "/items", {}, ALL - {"viewer"}),
    ("PATCH", "/org", {}, {"owner"}),
    ("PATCH", "/settings/reminders", {}, {"owner"}),
    ("DELETE", f"/locations/{uuid4()}", None, ADMINS),
]


@pytest.fixture(autouse=True)
def _no_throttle(monkeypatch):
    monkeypatch.setattr("app.services.auth._check_rate_limit", lambda *a, **k: True)


def _item(h, location, user_id, title):
    cat = client().post(f"{A}/items/categories", headers=h, json={"name": f"C {uuid4().hex[:6]}"})
    r = client().post(
        f"{A}/items",
        headers=h,
        json={
            "title": title,
            "location_id": location,
            "category_id": cat.json()["id"],
            "responsible_user_id": user_id,
            "expiry_date": "2099-01-01",
            "cycle_type": "yearly",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _user_id(h):
    return client().get(f"{A}/org/me", headers=h).json()["user_id"]


def test_each_role_reaches_only_its_pages():
    h, user = owner()
    here = loc(h, "Here")
    headers = {"owner": h}
    for role in sorted(ALL - {"owner"}):
        headers[role], _ = member(user["organization_id"], role, [here])
    wrong = []
    for method, path, body, allowed in PAGES:
        for role in sorted(ALL):
            status = client().request(method, A + path, headers=headers[role], json=body)
            code = status.status_code
            # 404 (unknown location) and 422 (empty item) mean the role check let them through.
            ok = code in (200, 404, 422) if role in allowed else code == 403
            if not ok or (code == 404 and "/locations/" not in path):
                wrong.append((method, path, role, code))
    assert wrong == []


def test_summary_covers_the_whole_org_own_locations_or_own_items():
    h, user = owner()
    here, there = loc(h, "Here"), loc(h, "There")
    sh, _ = member(user["organization_id"], "staff", [here])
    mh, _ = member(user["organization_id"], "manager", [here])
    _item(h, here, _user_id(sh), "Mine")
    _item(h, here, user["id"], "Colleague")
    _item(h, there, user["id"], "Elsewhere")

    def active(headers, query=""):
        r = client().get(f"{A}/dashboard/summary{query}", headers=headers)
        assert r.status_code == 200, r.text
        return r.json()["total_active"]

    assert active(h) == 3
    assert active(mh) == 2
    assert active(sh) == 2
    assert active(sh, "?mine=true") == 1


def test_staff_act_only_on_their_own_items_and_viewers_on_none():
    h, user = owner()
    here = loc(h, "Here")
    sh, _ = member(user["organization_id"], "staff", [here])
    vh, _ = member(user["organization_id"], "viewer", [here])
    mine = _item(h, here, _user_id(sh), "Mine")
    other = _item(h, here, user["id"], "Colleague")

    def renew(headers, item):
        body = {"new_expiry_date": "2100-01-01"}
        return client().post(f"{A}/items/{item}/renew", headers=headers, json=body).status_code

    assert client().get(f"{A}/items/{other}", headers=sh).status_code == 200
    assert client().get(f"{A}/items/{other}", headers=vh).status_code == 200
    assert renew(vh, mine) == 403
    assert renew(sh, other) == 403
    assert renew(sh, mine) == 200
