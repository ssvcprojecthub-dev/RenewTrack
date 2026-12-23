"""Renewal cycles through the real API (US-08, RT-201)."""

from __future__ import annotations

import csv
import io
from uuid import uuid4

import pytest

from tests.api.test_access_rules import A, _no_throttle, client, loc, member, owner
from tests.api.test_items import body, create, edit

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db


@pytest.fixture
def org():
    h, user = owner()
    return h, user["organization_id"], loc(h, "Here"), user["id"]


def detail(h, item_id):
    return client().get(f"{A}/items/{item_id}", headers=h).json()


@pytest.mark.parametrize(
    ("expiry", "cycle", "days", "suggested"),
    [
        ("2099-01-31", "monthly", None, "2099-02-28"),
        ("2099-11-30", "quarterly", None, "2100-02-28"),
        ("2096-02-29", "yearly", None, "2097-02-28"),
        ("2099-01-31", "custom", 45, "2099-03-17"),
        ("2099-01-31", "none", None, None),
        ("9999-12-31", "yearly", None, None),
    ],
)
def test_the_cycle_is_saved_and_gives_the_next_expiry(org, expiry, cycle, days, suggested):
    h, _, here, me = org
    sent = body(h, here, me, expiry_date=expiry, cycle_type=cycle, cycle_custom_days=days)
    seen = detail(h, create(h, sent).json()["id"])
    assert (seen["cycle_type"], seen["cycle_custom_days"]) == (cycle, days)
    assert seen["suggested_next_expiry"] == suggested


def test_the_suggestion_follows_edits_and_renewals(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, expiry_date="2099-01-31", cycle_type="monthly")).json()["id"]
    assert edit(h, item, cycle_type="yearly").json()["suggested_next_expiry"] == "2100-01-31"
    # The certificate may say another date than suggested; the next one counts from there.
    r = client().post(f"{A}/items/{item}/renew", headers=h, json={"new_expiry_date": "2100-02-28"})
    assert r.status_code == 200
    assert detail(h, item)["suggested_next_expiry"] == "2101-02-28"


@pytest.mark.parametrize("days", [None, 0, -1, 3651, 1.5, "soon"])
def test_a_custom_cycle_needs_a_sensible_number_of_days(org, days):
    h, _, here, me = org
    sent = body(h, here, me, cycle_type="custom", cycle_custom_days=days)
    assert create(h, sent).status_code == 422
    item = create(h, body(h, here, me)).json()["id"]
    assert edit(h, item, cycle_type="custom", cycle_custom_days=days).status_code == 422
    assert detail(h, item)["cycle_type"] == "none"


def test_who_may_change_or_see_the_cycle(org):
    h, org_id, here, me = org
    item = create(h, body(h, here, me, cycle_type="yearly")).json()["id"]
    got = {}
    for role in ("admin", "manager", "staff", "viewer"):
        mh, _ = member(org_id, role, [here])
        assert detail(mh, item)["suggested_next_expiry"] == "2100-01-01"
        got[role] = edit(mh, item, cycle_type="yearly").status_code
    assert got == {"admin": 200, "manager": 200, "staff": 403, "viewer": 403}
    stranger = owner()[0]
    assert edit(stranger, item, cycle_type="none").status_code == 404
    assert client().get(f"{A}/items/{item}", headers=stranger).status_code == 404


# CSV


def upload(h, *rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, ["title", "location", "expiry_date", "cycle_type", *rows[0]])
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {"title": f"T {uuid4().hex[:6]}", "location": "Here", "expiry_date": "2099-01-31"}
            | {"cycle_type": "custom"}
            | row
        )
    files = {"file": ("items.csv", buf.getvalue(), "text/csv")}
    return client().post(f"{A}/items/import", headers=h, files=files).json()


def test_custom_cycles_can_be_exported_and_imported(org):
    h, _, here, me = org
    create(h, body(h, here, me, cycle_type="custom", cycle_custom_days=45))
    create(h, body(h, here, me, cycle_type="yearly"))
    exported = client().get(f"{A}/items/export", headers=h).content
    client().post(
        f"{A}/items/import", headers=h, files={"file": ("items.csv", exported, "text/csv")}
    )
    items = client().get(f"{A}/items", headers=h).json()["data"]
    seen = sorted((i["cycle_type"], detail(h, i["id"])["cycle_custom_days"]) for i in items)
    assert [(c, d or 0) for c, d in seen] == [("custom", 45)] * 2 + [("yearly", 0)] * 2


@pytest.mark.parametrize("days", ["", "0", "3651", "1.5", "soon", "-3", "²"])
def test_importing_a_custom_cycle_needs_its_days(org, days):
    h, *_ = org
    upload(h, {"cycle_custom_days": days}, {"cycle_custom_days": "30"})
    items = client().get(f"{A}/items", headers=h).json()["data"]
    assert [detail(h, i["id"])["cycle_custom_days"] for i in items] == [30]


def test_importing_an_old_file_without_the_column(org):
    h, *_ = org
    csv_file = "title,location,expiry_date,cycle_type\nOld,Here,2099-01-31,yearly\n"
    client().post(
        f"{A}/items/import", headers=h, files={"file": ("items.csv", csv_file, "text/csv")}
    )
    items = client().get(f"{A}/items", headers=h).json()["data"]
    assert [i["cycle_type"] for i in items] == ["yearly"]
