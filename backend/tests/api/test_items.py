"""Creating, reading and editing items through the real API (US-06, RT-187)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.clock import system_clock
from app.db.session import SystemSessionLocal
from app.models import Document, Organization
from tests.api.test_access_rules import A, _no_throttle, client, loc, member, owner
from tests.api.test_role_views import _user_id

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db


def category(h):
    r = client().post(f"{A}/items/categories", headers=h, json={"name": f"C {uuid4().hex[:6]}"})
    return r.json()["id"]


def body(h, location, person, **changes):
    return {
        "title": "Fire permit",
        "location_id": location,
        "category_id": category(h),
        "responsible_user_id": person,
        "expiry_date": "2099-01-01",
        **changes,
    }


def create(h, data):
    return client().post(f"{A}/items", headers=h, json=data)


def edit(h, item_id, **changes):
    return client().patch(f"{A}/items/{item_id}", headers=h, json=changes)


def error(r):
    return r.status_code, r.json()["error"]["message"]


@pytest.fixture
def org():
    h, user = owner()
    return h, user["organization_id"], loc(h, "Here"), user["id"]


def test_a_new_item_keeps_everything_that_was_entered(org):
    h, _, here, me = org
    sent = body(
        h,
        here,
        me,
        issue_date="2098-01-01",
        cycle_type="custom",
        cycle_custom_days=45,
        issuing_authority="City Fire Department",
        reference_number="FSC/42",
        cost="120.50",
        notes="Back door\nAsk for Ravi",
        tags=["safety"],
    )
    r = create(h, sent)
    assert r.status_code == 201, r.text
    assert r.headers["location"] == f"{A}/items/{r.json()['id']}"
    seen = client().get(r.headers["location"], headers=h).json()
    assert {k: seen[k] for k in sent} == sent
    assert (seen["status"], seen["archived"]) == ("healthy", False)
    cycles = client().get(f"{r.headers['location']}/history", headers=h).json()
    assert [(c["expiry_date"], c["issue_date"], c["is_current"]) for c in cycles] == [
        ("2099-01-01", "2098-01-01", True)
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"title": " "},
        {"expiry_date": None},
        {"expiry_date": "2027-02-30"},
        {"issue_date": "2099-01-01"},
        {"cycle_type": "custom"},
        {"cycle_type": "half_yearly"},
        {"tags": ["x" * 51]},
        {"organization_id": str(uuid4())},
    ],
)
def test_invalid_items_are_refused_and_nothing_is_saved(org, changes):
    h, _, here, me = org
    r = create(h, body(h, here, me, **changes))
    assert (r.status_code, r.json()["error"]["code"]) == (422, "VALIDATION_ERROR")
    assert client().get(f"{A}/items", headers=h).json()["meta"]["total"] == 0


@pytest.mark.parametrize("field", ["location_id", "category_id", "responsible_user_id"])
def test_unknown_references_are_not_found(org, field):
    h, _, here, me = org
    assert create(h, {**body(h, here, me), field: str(uuid4())}).status_code == 404


def test_who_may_add_items_where(org):
    h, org_id, here, _ = org
    there = loc(h, "There")
    got = {}
    for role in ("admin", "manager", "staff", "viewer"):
        mh, _ = member(org_id, role, [here])
        mine = _user_id(mh)
        got[role] = [create(mh, body(h, place, mine)).status_code for place in (here, there)]
    assert got == {
        "admin": [201, 201],
        "manager": [201, 403],
        "staff": [201, 403],
        "viewer": [403, 403],
    }
    assert client().post(f"{A}/items", json=body(h, here, mine)).status_code == 401


def test_staff_add_items_only_for_themselves(org):
    h, org_id, here, me = org
    sh, _ = member(org_id, "staff", [here])
    assert create(sh, body(h, here, me)).status_code == 403


def test_the_responsible_person_must_be_able_to_renew_the_item(org):
    h, org_id, here, me = org
    there = loc(h, "There")
    sh, _ = member(org_id, "staff", [here])
    staff = _user_id(sh)
    elsewhere = _user_id(member(org_id, "manager", [there])[0])
    viewer = _user_id(member(org_id, "viewer", [here])[0])
    item = create(h, body(h, here, staff)).json()["id"]
    refused = (422, "Mem Ber cannot look after items at this location.")
    for person in (elsewhere, viewer):
        assert error(create(h, body(h, here, person))) == refused
        assert error(edit(h, item, responsible_user_id=person)) == refused
    assert edit(h, item, responsible_user_id=me).status_code == 200


def test_people_see_only_items_at_their_locations(org):
    h, org_id, here, me = org
    there = loc(h, "There")
    ours, theirs = (create(h, body(h, p, me)).json()["id"] for p in (here, there))
    vh, _ = member(org_id, "viewer", [here])
    assert [i["id"] for i in client().get(f"{A}/items", headers=vh).json()["data"]] == [ours]
    assert client().get(f"{A}/items/{ours}", headers=vh).status_code == 200
    assert client().get(f"{A}/items/{theirs}", headers=vh).status_code == 404
    assert client().get(f"{A}/items/{ours}", headers=owner()[0]).status_code == 404


def test_the_free_plan_allows_ten_active_items(org):
    h, org_id, here, me = org
    with SystemSessionLocal() as s, s.begin():
        s.get(Organization, UUID(org_id)).plan = "free"
    data = body(h, here, me)
    ids = [create(h, data).json()["id"] for _ in range(10)]
    r = create(h, data)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "PLAN_LIMIT_ITEMS")
    client().post(f"{A}/items/{ids[0]}/archive", headers=h)
    assert create(h, data).status_code == 201


def test_status_uses_the_date_at_the_location(org, monkeypatch):
    """At noon UTC it is already tomorrow in Kiritimati, and still today in Pago Pago."""
    h, _, _, me = org
    noon = datetime(2027, 6, 15, 12, tzinfo=UTC)
    monkeypatch.setattr(type(system_clock), "now_utc", lambda _: noon)
    places = {}
    for zone in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):
        r = client().post(f"{A}/locations", headers=h, json={"name": zone, "timezone": zone})
        places[zone] = r.json()["id"]
    seen = {}
    for zone, place in places.items():
        r = create(h, body(h, place, me, expiry_date="2027-06-15")).json()
        seen[zone] = (r["status"], r["days_until_expiry"])
    assert seen == {
        "Pacific/Kiritimati": ("expired", -1),
        "Pacific/Pago_Pago": ("expiring_7", 0),
    }


@pytest.mark.parametrize(
    ("days", "status"),
    [(-1, "expired"), (0, "expiring_7"), (8, "expiring_30"), (31, "expiring_90"), (91, "healthy")],
)
def test_statuses_of_new_items(org, days, status):
    h, _, here, me = org
    expiry = datetime.now(UTC).date() + timedelta(days=days)
    assert create(h, body(h, here, me, expiry_date=str(expiry))).json()["status"] == status


# Editing with the same form


def test_a_custom_cycle_always_has_its_days(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, cycle_type="yearly")).json()["id"]
    assert error(edit(h, item, cycle_type="custom")) == (
        422,
        "Enter the number of days for a custom cycle.",
    )
    assert edit(h, item, cycle_type="custom", cycle_custom_days=45).status_code == 200
    assert edit(h, item, cycle_custom_days=None).status_code == 422
    assert edit(h, item, cycle_type="monthly").json()["cycle_custom_days"] is None


@pytest.mark.parametrize(
    "changes", [{"reference_number": "x" * 101}, {"tags": ["x" * 51]}, {"cost": "99999999999"}]
)
def test_too_long_values_are_refused_when_editing(org, changes):
    h, _, here, me = org
    item = create(h, body(h, here, me)).json()["id"]
    assert edit(h, item, **changes).status_code == 422


# Activity


def test_activity_of_one_item_includes_its_documents(org):
    h, org_id, here, me = org
    item, other = (create(h, body(h, here, me)).json()["id"] for _ in range(2))
    edit(h, item, title="Fire certificate")
    with SystemSessionLocal() as s, s.begin():
        doc = Document(
            organization_id=UUID(org_id),
            item_id=UUID(item),
            storage_key=uuid4().hex,
            original_name="cert.pdf",
            content_type="application/pdf",
            size_bytes=1,
            status="active",
            uploaded_by=UUID(me),
        )
        s.add(doc)
        s.flush()
        doc_id = str(doc.id)
    assert client().delete(f"{A}/documents/{doc_id}", headers=h).status_code == 204

    def activity(headers, item_id):
        return client().get(f"{A}/audit?item_id={item_id}", headers=headers)

    seen = activity(h, item).json()["data"]
    assert [e["action"] for e in seen] == ["document.deleted", "item.updated", "item.created"]
    assert seen[1]["changes"] == {"title": {"from": "Fire permit", "to": "Fire certificate"}}
    assert [e["action"] for e in activity(h, other).json()["data"]] == ["item.created"]
    assert activity(owner()[0], item).json()["data"] == []
    assert activity(member(org_id, "manager", [here])[0], item).status_code == 403


# The database refuses bad rows even if the code does not (RT-181)


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ("UPDATE item_cycles SET issue_date = expiry_date WHERE item_id = :i", "issue_before"),
        (
            "UPDATE compliance_items SET cycle_type = 'custom', cycle_custom_days = 0"
            " WHERE id = :i",
            "custom_days",
        ),
        ("UPDATE compliance_items SET cycle_type = 'custom' WHERE id = :i", "custom_days"),
        ("UPDATE compliance_items SET location_id = :foreign WHERE id = :i", "same_org"),
        (
            "INSERT INTO item_cycles (id, organization_id, item_id, expiry_date, is_current)"
            " SELECT gen_random_uuid(), organization_id, item_id, expiry_date, true"
            " FROM item_cycles WHERE item_id = :i",
            "one_current",
        ),
    ],
)
def test_database_rules(org, change, rule):
    h, _, here, me = org
    item = create(h, body(h, here, me)).json()["id"]
    foreign = loc(owner()[0], "Foreign")
    with pytest.raises(IntegrityError, match=rule), SystemSessionLocal() as s, s.begin():
        values = {"i": item, "foreign": foreign}
        s.execute(text(change), {k: v for k, v in values.items() if f":{k}" in change})


def test_dates_stay_dates(org):
    h, _, here, me = org
    leap = create(h, body(h, here, me, expiry_date="2028-02-29")).json()
    assert date.fromisoformat(leap["expiry_date"]) == date(2028, 2, 29)
