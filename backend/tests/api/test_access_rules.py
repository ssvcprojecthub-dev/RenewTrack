"""Role hierarchy, location scope and cross-tenant reference rules, through the real API."""

import io
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db.session import SystemSessionLocal
from app.main import app
from app.models import (
    ItemTemplate,
    Membership,
    MembershipLocation,
    Organization,
    TemplateItem,
    User,
)
from tests.accounts import register_and_login

pytestmark = pytest.mark.db
PW = "Str0ng-Password!"
A = "/api/v1"


@pytest.fixture(autouse=True)
def _no_throttle(monkeypatch):
    monkeypatch.setattr("app.services.auth._check_rate_limit", lambda *a, **k: True)


def client():
    return TestClient(app, raise_server_exceptions=False)


def owner():
    r = register_and_login(
        client(),
        organization_name="Org X",
        name="Own Er",
        email=f"o-{uuid4().hex[:10]}@example.com",
        password=PW,
        timezone="UTC",
    )
    with SystemSessionLocal() as s, s.begin():  # the free plan allows only one location
        org = s.get(Organization, UUID(r.json()["user"]["organization_id"]))
        assert org is not None
        org.plan = "pro"
    return {"Authorization": "Bearer " + r.json()["access_token"]}, r.json()["user"]


def member(org_id, role, locs=()):
    email = f"m-{uuid4().hex[:10]}@example.com"
    with SystemSessionLocal() as s, s.begin():
        u = User(email=email, name="Mem Ber", password_hash=hash_password(PW), status="active")
        s.add(u)
        s.flush()
        m = Membership(organization_id=UUID(org_id), user_id=u.id, role=role, status="active")
        s.add(m)
        s.flush()
        for lid in locs:
            s.add(
                MembershipLocation(
                    organization_id=UUID(org_id), membership_id=m.id, location_id=UUID(lid)
                )
            )
        mid = str(m.id)
    r = client().post(A + "/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}, mid


def loc(h, name):
    r = client().post(A + "/locations", headers=h, json={"name": name, "timezone": "UTC"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def owner_mid(h):
    return client().get(A + "/org/me", headers=h).json()["membership_id"]


def test_admin_cannot_deactivate_owner():
    h, u = owner()
    ah, _ = member(u["organization_id"], "admin")
    r = client().patch(
        f"{A}/org/members/{owner_mid(h)}", headers=ah, json={"status": "deactivated"}
    )
    assert r.status_code == 403, r.text


def test_admin_cannot_demote_owner():
    h, u = owner()
    ah, _ = member(u["organization_id"], "admin")
    r = client().patch(f"{A}/org/members/{owner_mid(h)}", headers=ah, json={"role": "viewer"})
    assert r.status_code == 403, r.text


def test_last_owner_cannot_demote_self():
    h, _ = owner()
    r = client().patch(f"{A}/org/members/{owner_mid(h)}", headers=h, json={"role": "viewer"})
    assert r.status_code == 422, r.text


def _csv(h, location, cycle=""):
    data = (
        "title,category,location,expiry_date,cycle_type\n"
        f"Licence X,General,{location},2027-05-01,{cycle}\n"
    )
    return client().post(
        A + "/items/import",
        headers=h,
        files={"file": ("a.csv", io.BytesIO(data.encode()), "text/csv")},
    )


def test_manager_cannot_import_into_other_location():
    h, u = owner()
    mine = loc(h, "Mine")
    loc(h, "Other")
    mh, _ = member(u["organization_id"], "manager", [mine])
    r = _csv(mh, "Other")
    assert r.json()["rows_imported"] == 0, r.text


def test_import_accepts_own_location_and_rejects_unknown_cycle():
    h, u = owner()
    mine = loc(h, "Mine")
    mh, _ = member(u["organization_id"], "manager", [mine])
    assert _csv(mh, "Mine").json()["rows_imported"] == 1
    assert _csv(mh, "Mine", "fortnightly").json()["rows_imported"] == 0


def test_owner_can_step_down_when_another_owner_exists():
    h, u = owner()
    member(u["organization_id"], "owner")
    r = client().patch(f"{A}/org/members/{owner_mid(h)}", headers=h, json={"role": "admin"})
    assert r.status_code == 200, r.text


def test_admin_can_still_manage_staff():
    _, u = owner()
    ah, _ = member(u["organization_id"], "admin")
    _, sid = member(u["organization_id"], "staff")
    r = client().patch(f"{A}/org/members/{sid}", headers=ah, json={"role": "viewer"})
    assert r.status_code == 200, r.text


def test_import_unknown_location_is_an_error():
    h, _ = owner()
    loc(h, "Mine")
    r = _csv(h, "Typo Clinic")
    assert r.json()["rows_imported"] == 0, r.text


def test_manager_cannot_apply_template_to_other_location():
    h, u = owner()
    mine, other = loc(h, "Mine"), loc(h, "Other")
    mh, _ = member(u["organization_id"], "manager", [mine])
    with SystemSessionLocal() as s, s.begin():
        tpl = ItemTemplate(industry=f"t-{uuid4().hex[:12]}", name="Clinic")
        s.add(tpl)
        s.flush()
        licence = TemplateItem(
            template_id=tpl.id, title="Licence", category="Safety", default_cycle="yearly"
        )
        s.add(licence)
        s.flush()
        tid = tpl.id
        chosen = [{"template_item_id": str(licence.id), "expiry_date": "2027-05-01"}]
    url = f"{A}/templates/{tid}/apply"
    assert (
        client().post(url, headers=mh, json={"location_id": other, "items": chosen}).status_code
        == 403
    )
    ok = client().post(url, headers=mh, json={"location_id": mine, "items": chosen})
    assert ok.json()["created_count"] == 1, ok.text


def test_foreign_location_cannot_be_assigned_to_member():
    h1, u1 = owner()
    h2, _ = owner()
    foreign = loc(h2, "Foreign")
    _, mid = member(u1["organization_id"], "staff")
    r = client().patch(f"{A}/org/members/{mid}", headers=h1, json={"location_ids": [foreign]})
    assert r.status_code == 404, r.text


def test_foreign_category_rejected_on_item():
    h1, u1 = owner()
    h2, _ = owner()
    l1 = loc(h1, "Mine")
    c = client().post(A + "/items/categories", headers=h2, json={"name": "Secret"}).json()["id"]
    r = client().post(
        A + "/items",
        headers=h1,
        json={
            "title": "Item",
            "category_id": c,
            "location_id": l1,
            "responsible_user_id": u1["id"],
            "expiry_date": "2027-05-01",
            "cycle_type": "none",
        },
    )
    assert r.status_code in (404, 422), r.text


def test_bad_thresholds_do_not_break_items():
    h, _ = owner()
    loc(h, "Mine")
    _csv(h, "Mine")
    r = client().patch(A + "/org", headers=h, json={"status_thresholds": {"expiring_7": 100}})
    after = client().get(A + "/items", headers=h)
    assert (r.status_code, after.status_code) == (422, 200), (r.text, after.text)


def test_null_title_is_not_a_500():
    h, _ = owner()
    loc(h, "Mine")
    _csv(h, "Mine")
    i = client().get(A + "/items", headers=h).json()["data"][0]["id"]
    r = client().patch(f"{A}/items/{i}", headers=h, json={"title": None})
    assert r.status_code == 422, r.text


def test_renew_must_be_later():
    h, _ = owner()
    loc(h, "Mine")
    _csv(h, "Mine")
    i = client().get(A + "/items", headers=h).json()["data"][0]["id"]
    r = client().post(f"{A}/items/{i}/renew", headers=h, json={"new_expiry_date": "2020-01-01"})
    assert r.status_code == 422, r.text
