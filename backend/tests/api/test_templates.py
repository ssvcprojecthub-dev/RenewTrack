"""Items from an industry template (US-10, RT-215, RT-216)."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.db.session import SystemSessionLocal
from app.models import ItemTemplate, Organization, TemplateItem
from app.seeds.templates import TEMPLATES, seed
from tests.api.test_access_rules import A, _no_throttle, client, loc
from tests.api.test_escalation import person
from tests.api.test_reminder_engine import Org

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db


@pytest.fixture
def org():
    seed()
    return Org()


def templates(headers):
    r = client().get(f"{A}/templates", headers=headers)
    assert r.status_code == 200, r.text
    return {t["industry"]: t for t in r.json()}


def pick(template, *titles, expiry="2027-05-01"):
    ids = {i["title"]: i["id"] for i in template["items"]}
    return [{"template_item_id": ids[t], "expiry_date": expiry} for t in titles]


def apply(headers, template, location, items, **body):
    return client().post(
        f"{A}/templates/{template['id']}/apply",
        headers=headers,
        json={"location_id": location, "items": items, **body},
    )


def items_of(headers):
    r = client().get(f"{A}/items", headers=headers, params={"sort": "title"})
    return r.json()["data"]


def test_seeding_again_adds_nothing():
    def counts():
        with SystemSessionLocal() as s:
            ours = select(ItemTemplate.id).where(ItemTemplate.industry.in_(TEMPLATES))
            return [
                s.scalar(select(func.count()).select_from(ours.subquery())),
                s.scalar(select(func.count()).where(TemplateItem.template_id.in_(ours))),
            ]

    seed()
    before = counts()
    seed()
    assert counts() == before == [3, sum(len(t["items"]) for t in TEMPLATES.values())]


def test_templates_list_their_suggestions(org):
    clinic = templates(org.h)["clinic"]
    assert clinic["name"] == "Clinic / Diagnostic lab" and clinic["description"]
    fire = next(i for i in clinic["items"] if i["title"] == "Fire safety certificate")
    assert (fire["category"], fire["default_cycle"], fire["already_there"]) == (
        "Safety",
        "yearly",
        False,
    )
    one = client().get(f"{A}/templates/{clinic['id']}", headers=org.h)
    assert one.json() == clinic
    assert client().get(f"{A}/templates/{uuid4()}", headers=org.h).status_code == 404


def test_only_what_was_chosen_is_created_with_its_own_date(org):
    maya = person(org, "manager", org.here)
    clinic = templates(org.h)["clinic"]
    chosen = [
        *pick(clinic, "Fire safety certificate", expiry="2027-03-31"),
        *pick(clinic, "Equipment calibration", expiry="2020-01-15"),  # already expired
    ]
    r = apply(org.h, clinic, org.here, chosen, responsible_user_id=maya.id)
    assert r.status_code == 200 and r.json()["created_count"] == 2, r.text
    calibration, fire = items_of(org.h)
    assert [calibration["id"], fire["id"]] == r.json()["item_ids"][::-1]
    assert (fire["title"], fire["expiry_date"]) == ("Fire safety certificate", "2027-03-31")
    assert (calibration["expiry_date"], calibration["status"]) == ("2020-01-15", "expired")
    for item in (fire, calibration):
        assert item["responsible_user_id"] == maya.id and item["location_id"] == str(org.here)
        assert item["cycle_type"] == "yearly"
    # Each item has a history and an activity of its own.
    history = client().get(f"{A}/items/{fire['id']}/history", headers=org.h).json()
    assert [c["expiry_date"] for c in history] == ["2027-03-31"]
    log = client().get(f"{A}/audit", headers=org.h, params={"item_id": fire["id"]}).json()["data"]
    assert [e["action"] for e in log] == ["item.created"]


def test_what_is_already_there(org):
    there = loc(org.h, "East Branch")
    school = templates(org.h)["school"]
    apply(org.h, school, org.here, pick(school, "Fire safety certificate"))

    def known(location, template=school):
        url = f"{A}/templates/{template['id']}"
        r = client().get(url, headers=org.h, params={"location_id": location})
        return [i["title"] for i in r.json()["items"] if i["already_there"]]

    assert known(org.here) == ["Fire safety certificate"]
    assert known(org.here, templates(org.h)["clinic"]) == ["Fire safety certificate"]
    assert known(there) == []
    (item,) = items_of(org.h)
    client().post(f"{A}/items/{item['id']}/archive", headers=org.h)
    assert known(org.here) == []


def test_categories_are_reused(org):
    c = client()
    own = c.post(f"{A}/items/categories", headers=org.h, json={"name": "safety"}).json()["id"]
    school = templates(org.h)["school"]
    two = pick(school, "Fire safety certificate", "Building safety certificate")
    assert apply(org.h, school, org.here, two).status_code == 200
    assert {i["category_id"] for i in items_of(org.h)} == {own}


@pytest.mark.parametrize(
    "change",
    [
        lambda items: [],
        lambda items: items + items,
        lambda items: [{**items[0], "expiry_date": None}],
        lambda items: [{**items[0], "expiry_date": "soon"}],
        lambda items: [{"template_item_id": items[0]["template_item_id"]}],
    ],
    ids=["nothing", "twice", "no date", "bad date", "date left out"],
)
def test_what_is_refused(org, change):
    clinic = templates(org.h)["clinic"]
    items = change(pick(clinic, "Fire safety certificate"))
    assert apply(org.h, clinic, org.here, items).status_code == 422
    assert items_of(org.h) == []


def test_an_item_of_another_template(org):
    all_ = templates(org.h)
    mixed = pick(all_["clinic"], "Equipment calibration") + pick(
        all_["school"], "Transport vehicle permit"
    )
    assert apply(org.h, all_["clinic"], org.here, mixed).status_code == 404
    assert items_of(org.h) == []


def test_the_free_plan_creates_all_or_nothing(org):
    with SystemSessionLocal() as s, s.begin():
        s.get_one(Organization, UUID(str(org.id))).plan = "free"
    for _ in range(9):
        org.item()
    clinic = templates(org.h)["clinic"]
    two = pick(clinic, "Fire safety certificate", "Equipment calibration")
    r = apply(org.h, clinic, org.here, two)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "PLAN_LIMIT_ITEMS")
    assert len(items_of(org.h)) == 9
    assert apply(org.h, clinic, org.here, two[:1]).status_code == 200


def test_who_may_use_a_template(org):
    clinic = templates(org.h)["clinic"]
    one = pick(clinic, "Fire safety certificate")
    there = loc(org.h, "East Branch")
    manager, staff, viewer = (person(org, r, org.here) for r in ("manager", "staff", "viewer"))
    assert apply(None, clinic, org.here, one).status_code == 401
    assert apply(viewer.h, clinic, org.here, one).status_code == 403
    assert apply(manager.h, clinic, there, one).status_code == 403
    # Staff add items for themselves only.
    given = apply(staff.h, clinic, org.here, one, responsible_user_id=manager.id)
    assert given.status_code == 403
    assert items_of(org.h) == []
    assert apply(staff.h, clinic, org.here, one).status_code == 200
    assert apply(manager.h, clinic, org.here, one, responsible_user_id=staff.id).status_code == 200
    assert {i["responsible_user_id"] for i in items_of(org.h)} == {staff.id}
    # Someone who cannot look after items there.
    assert apply(org.h, clinic, org.here, one, responsible_user_id=viewer.id).status_code == 422


def test_other_organizations_and_locations_stay_unknown(org):
    clinic = templates(org.h)["clinic"]
    one, url = pick(clinic, "Fire safety certificate"), f"{A}/templates/{clinic['id']}"
    outsider = Org()
    assert apply(outsider.h, clinic, org.here, one).status_code == 404
    elsewhere = person(org, "manager", loc(org.h, "East Branch"))
    for who in (outsider, elsewhere):
        r = client().get(url, headers=who.h, params={"location_id": org.here})
        assert r.status_code == 404
