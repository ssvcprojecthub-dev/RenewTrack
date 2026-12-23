"""Search, filters, order and paging of the item list (US-17, RT-265)."""

from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import UTC, datetime, timedelta
from time import perf_counter
from uuid import UUID, uuid4

import pytest

from app.db.session import SystemSessionLocal
from app.seeds.load_test import add_items
from tests.api.test_access_rules import A, _no_throttle, client, loc, member, owner
from tests.api.test_items import body, create

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db


@pytest.fixture
def org():
    h, user = owner()
    return h, loc(h, "Here"), user["id"], user["organization_id"]


def find(h, **query):
    r = client().get(f"{A}/items", headers=h, params=query)
    assert r.status_code == 200, r.text
    return r.json()


def titles(h, **query):
    return [i["title"] for i in find(h, **query)["data"]]


def in_days(n):
    return (datetime.now(UTC).date() + timedelta(days=n)).isoformat()


def add(h, here, me, title, days=100, **changes):
    r = create(h, body(h, here, me, title=title, expiry_date=in_days(days), **changes))
    assert r.status_code == 201, r.text
    return r.json()


# Status


def test_a_status_finds_every_item_on_every_page(org):
    """It used to look only at the items of the current page."""
    h, here, me, _ = org
    for n in range(4):
        add(h, here, me, f"Due {n}", days=1)
    for n in range(3):
        add(h, here, me, f"Fine {n}", days=300)
    second = find(h, status="healthy", page=2, page_size=2)
    assert (len(second["data"]), second["meta"]["total"]) == (1, 3)
    assert find(h, status="expiring_7", page_size=1)["meta"]["total"] == 4


def test_the_status_follows_the_time_zone_of_each_location(org):
    """These two places never have the same date."""
    h, here, me, _ = org
    places = [here]
    for zone in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):
        r = client().post(f"{A}/locations", headers=h, json={"name": zone, "timezone": zone})
        places.append(r.json()["id"])
    for place in places:
        for days in (-2, -1, 0, 1, 6, 7, 8, 9, 29, 30, 31, 32, 89, 90, 91, 92):
            add(h, place, me, f"{place[:4]} {days}", days=days)
    listed = Counter(i["status"] for i in find(h, page_size=100)["data"])
    assert sum(listed.values()) == 48 and len(listed) == 5
    for status, count in listed.items():
        found = find(h, status=status, page_size=100)
        assert {i["status"] for i in found["data"]} == {status}
        assert found["meta"]["total"] == count
    dashboard = client().get(f"{A}/dashboard/summary", headers=h).json()["totals"]
    assert {s: dashboard[s] for s in listed} == dict(listed)


def test_a_status_never_brings_back_archived_items(org):
    h, here, me, _ = org
    item = add(h, here, me, "Old permit", days=-5)["id"]
    assert client().post(f"{A}/items/{item}/archive", headers=h).status_code == 200
    assert titles(h, status="expired", include_archived=True) == []
    assert titles(h, status="archived") == ["Old permit"]


# Search


def test_search_looks_for_every_word_in_title_reference_and_authority(org):
    h, here, me, _ = org
    add(h, here, me, "Fire Safety Certificate", reference_number="FSC/42")
    add(h, here, me, "Fire extinguishers", issuing_authority="City Council")
    add(h, here, me, "Lift inspection")
    for q, expected in {
        "FIRE": 2,
        "certificate fire": 1,
        "fire council": 1,
        "fsc/42": 1,
        "fire lift": 0,
        "  ": 3,
    }.items():
        assert len(titles(h, q=q)) == expected, q


@pytest.mark.parametrize("q", ["%", "_", "\\", "100%", "a_b"])
def test_search_takes_signs_literally(org, q):
    h, here, me, _ = org
    add(h, here, me, "Plain permit")
    assert titles(h, q=q) == []
    add(h, here, me, f"Permit {q} x")
    assert titles(h, q=q) == [f"Permit {q} x"]


# Filters


def test_filters_combine(org):
    h, here, me, _ = org
    there = loc(h, "There")
    wanted = add(h, here, me, "Fire permit", days=3)
    add(h, there, me, "Fire permit there", days=3)
    add(h, here, me, "Fire permit later", days=60)
    add(h, here, me, "Lift permit", days=3)
    both = {"q": "fire", "location_id": here, "status": "expiring_7"}
    assert [i["id"] for i in find(h, **both)["data"]] == [wanted["id"]]
    assert titles(h, category_id=wanted["category_id"]) == ["Fire permit"]
    assert len(titles(h, responsible_user_id=me)) == 4
    assert titles(h, responsible_user_id=str(uuid4())) == []
    assert titles(h, expiry_from=in_days(59), expiry_to=in_days(60)) == ["Fire permit later"]
    assert titles(h, expiry_from=in_days(60), expiry_to=in_days(59)) == []


# Order and pages


def test_the_most_urgent_item_comes_first_and_archived_ones_last(org):
    h, here, me, _ = org
    add(h, here, me, "beta", days=5)
    add(h, here, me, "Alpha", days=50)
    add(h, here, me, "Gamma", days=-1)
    old = add(h, here, me, "Delta", days=-90)["id"]
    client().post(f"{A}/items/{old}/archive", headers=h)
    assert titles(h) == ["Gamma", "beta", "Alpha"]
    assert titles(h, include_archived=True) == ["Gamma", "beta", "Alpha", "Delta"]
    assert titles(h, sort="-expiry_date") == ["Alpha", "beta", "Gamma"]
    assert titles(h, sort="title") == ["Alpha", "beta", "Gamma"]
    assert titles(h, sort="-title") == ["Gamma", "beta", "Alpha"]


@pytest.mark.parametrize("sort", ["expiry_date", "-expiry_date", "title", "-title"])
def test_pages_hold_each_item_once_even_when_all_are_equal(org, sort):
    h, here, me, _ = org
    for _ in range(7):
        add(h, here, me, "Same")
    ids = [i["id"] for p in (1, 2, 3) for i in find(h, sort=sort, page=p, page_size=3)["data"]]
    assert len(ids) == len(set(ids)) == 7
    beyond = find(h, page=9, page_size=3)
    assert (beyond["data"], beyond["meta"]["total"]) == ([], 7)


@pytest.mark.parametrize(
    "query",
    [
        {"status": "late"},
        {"sort": "cost"},
        {"page": 0},
        {"page": 10**30},
        {"page_size": 101},
        {"location_id": "x"},
        {"q": "x" * 101},
        {"color": "red"},
    ],
)
def test_wrong_filters_are_refused(org, query):
    r = client().get(f"{A}/items", headers=org[0], params=query)
    assert (r.status_code, r.json()["error"]["code"]) == (422, "VALIDATION_ERROR")


# Who sees what


def test_filters_never_reach_beyond_what_the_user_may_see(org):
    h, here, me, org_id = org
    there = loc(h, "There")
    add(h, here, me, "Fire here", days=-1)
    add(h, there, me, "Fire there", days=-1)
    for role in ("manager", "staff", "viewer"):
        mh, _ = member(org_id, role, [here])
        visible = titles(mh, q="fire", status="expired", include_archived=True)
        everything = role == "viewer" and len(titles(mh)) == 2
        assert visible == (["Fire here", "Fire there"] if everything else ["Fire here"]), role
        if not everything:
            assert titles(mh, location_id=there) == []

    stranger, _ = owner()
    for query in ({}, {"location_id": here}, {"responsible_user_id": me}, {"q": "fire"}):
        assert titles(stranger, **query) == []
    assert client().get(f"{A}/items").status_code == 401


# Export (US-19)


def test_the_export_holds_what_the_list_shows(org):
    h, here, me, org_id = org
    there = loc(h, "There")
    add(h, here, me, "Fire late", days=-1)
    add(h, here, me, "Fire fine", days=300)
    add(h, there, me, "Fire late there", days=-2)

    def exported(headers, **query):
        r = client().get(f"{A}/items/export", headers=headers, params=query)
        assert r.status_code == 200, r.text
        return [row["title"] for row in csv.DictReader(io.StringIO(r.text))]

    for query in ({}, {"status": "expired"}, {"q": "fine"}, {"location_id": there}):
        assert exported(h, **query) == titles(h, **query)
    manager, _ = member(org_id, "manager", [here])
    assert exported(manager, sort="title") == ["Fire fine", "Fire late"]


# Speed (RT-263)


def test_the_list_is_fast_with_5000_items(org):
    """The target is 2 seconds. This normally takes a small part of that."""
    h, _, me, org_id = org
    with SystemSessionLocal() as s, s.begin():
        add_items(s, UUID(org_id), UUID(me))
    assert find(h)["meta"]["total"] == 4800
    for query in (
        {},
        {"status": "expiring_30"},
        {"q": "certificate 04999"},
        {"status": "healthy", "q": "lift", "sort": "-title", "page_size": 100},
        {"page": 48, "page_size": 100},
    ):
        start = perf_counter()
        found = find(h, **query)
        took = perf_counter() - start
        assert found["data"] and took < 2, (query, took)
        print(f"{took * 1000:.0f} ms", query)
