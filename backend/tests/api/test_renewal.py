"""Renewing items through the real API (US-09, RT-208)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.db.session import SystemSessionLocal
from app.models import ComplianceItem, Document, ReminderLog
from tests.api.test_access_rules import A, _no_throttle, client, loc, member, owner
from tests.api.test_items import body, create, error
from tests.api.test_role_views import _user_id

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db
TOO_EARLY = (422, "The new expiry date must be after the current expiry date.")


def day(n: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=n)).isoformat()


@pytest.fixture
def org():
    h, user = owner()
    return h, user["organization_id"], loc(h, "Here"), user["id"]


def renew(h, item, new, **more):
    return client().post(
        f"{A}/items/{item}/renew", headers=h, json={"new_expiry_date": new, **more}
    )


def get(h, path):
    return client().get(f"{A}{path}", headers=h).json()


def test_renewing_resets_the_status_everywhere_and_keeps_history(org):
    h, org_id, here, me = org
    mh, _ = member(org_id, "manager", [here])
    item = create(h, body(h, here, me, expiry_date=day(-3), issue_date=day(-368))).json()
    assert item["status"] == "expired"

    r = renew(mh, item["id"], day(362), issue_date=day(0))
    assert (r.status_code, r.json()["status"], r.json()["expiry_date"]) == (
        200,
        "healthy",
        day(362),
    )
    seen = get(h, f"/items/{item['id']}")
    assert (seen["status"], seen["expiry_date"], seen["issue_date"]) == (
        "healthy",
        day(362),
        day(0),
    )
    current, old = get(h, f"/items/{item['id']}/history")
    assert (current["is_current"], current["expiry_date"], current["renewed_at"]) == (
        True,
        day(362),
        None,
    )
    assert (old["is_current"], old["expiry_date"], old["issue_date"]) == (False, day(-3), day(-368))
    assert (old["renewed_by"], old["renewed_by_name"]) == (_user_id(mh), "Mem Ber")
    assert datetime.now(UTC) - datetime.fromisoformat(old["renewed_at"]) < timedelta(minutes=1)
    totals = get(h, "/dashboard/summary")["totals"]
    assert (totals["expired"], totals["healthy"]) == (0, 1)


def test_the_renewal_is_audited(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, expiry_date="2099-01-31")).json()["id"]
    renew(h, item, "2100-01-31", issue_date="2099-01-15")
    renew(h, item, "2099-01-31")  # refused, so not logged
    entries = get(h, f"/audit?item_id={item}")["data"]
    assert [e["action"] for e in entries] == ["item.renewed", "item.created"]
    assert entries[0]["actor_user_id"] == me
    assert entries[0]["changes"] == {
        "expiry_date": {"from": "2099-01-31", "to": "2100-01-31"},
        "issue_date": {"from": None, "to": "2099-01-15"},
    }


def test_dates_that_make_no_sense_are_refused(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, expiry_date="2099-01-31")).json()["id"]
    assert error(renew(h, item, "2099-01-30")) == TOO_EARLY
    assert error(renew(h, item, "2099-01-31", confirm_earlier_date=True)) == TOO_EARLY
    assert renew(h, item, "2100-01-31", issue_date="2100-01-31").status_code == 422
    assert renew(h, item, "2099-02-30").status_code == 422
    assert renew(h, item, None).status_code == 422
    assert len(get(h, f"/items/{item}/history")) == 1


def test_a_wrong_date_can_be_corrected_to_an_earlier_one(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, expiry_date="2099-01-31")).json()["id"]
    r = renew(h, item, "2098-01-31", confirm_earlier_date=True)
    assert (r.status_code, r.json()["expiry_date"]) == (200, "2098-01-31")
    seen = [(c["expiry_date"], c["is_current"]) for c in get(h, f"/items/{item}/history")]
    assert seen == [("2098-01-31", True), ("2099-01-31", False)]


def test_history_is_newest_first(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, expiry_date="2095-01-31")).json()["id"]
    for year in (2096, 2097, 2098):
        assert renew(h, item, f"{year}-01-31").status_code == 200
    seen = [c["expiry_date"][:4] for c in get(h, f"/items/{item}/history")]
    assert seen == ["2098", "2097", "2096", "2095"]


def test_renewing_twice_at_the_same_time_counts_once(org):
    h, _, here, me = org
    item = create(h, body(h, here, me, expiry_date="2099-01-31")).json()["id"]
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda _: renew(h, item, "2100-01-31").status_code, range(4)))
    assert sorted(codes) == [200, 422, 422, 422]
    assert len(get(h, f"/items/{item}/history")) == 2


def test_only_unsent_reminders_of_the_old_cycle_are_cancelled(org):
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
    assert renew(h, item, "2100-01-01").status_code == 200
    with SystemSessionLocal() as s:
        rows = s.scalars(select(ReminderLog).where(ReminderLog.organization_id == UUID(org_id)))
        seen = {(str(r.item_id), r.offset_days): r.status for r in rows}
    assert seen == {(item, 7): "cancelled", (item, 30): "sent", (other, 7): "pending"}


def test_documents_stay_with_the_cycle_they_were_added_to(org):
    h, _, here, me = org
    item = create(h, body(h, here, me)).json()["id"]
    file = {"filename": "a.pdf", "content_type": "application/pdf", "size_bytes": 10}
    docs = []
    for _ in range(2):
        r = client().post(f"{A}/items/{item}/documents", headers=h, json=file)
        assert r.status_code in (200, 201), r.text
        docs.append(r.json()["document_id"])
        renew(h, item, "2100-01-01")
    current, old = (c["id"] for c in get(h, f"/items/{item}/history"))
    with SystemSessionLocal() as s:
        assert [str(s.get(Document, UUID(d)).cycle_id) for d in docs] == [old, current]


def test_who_may_renew(org):
    h, org_id, here, me = org
    there = loc(h, "There")
    got = {}
    for role in ("admin", "manager", "staff", "viewer"):
        mh, _ = member(org_id, role, [here])
        mine = me if role == "viewer" else _user_id(mh)
        items = [
            create(h, body(h, p, w)).json()["id"]
            for p, w in ((here, mine), (here, me), (there, me))
        ]
        got[role] = [renew(mh, i, "2100-01-01").status_code for i in items]
    assert got == {
        "admin": [200, 200, 200],
        "manager": [200, 200, 404],
        "staff": [200, 403, 404],
        "viewer": [403, 403, 403],
    }
    assert renew(owner()[0], items[0], "2100-01-01").status_code == 404
    assert renew({}, items[0], "2100-01-01").status_code == 401
    assert renew(h, str(uuid4()), "2100-01-01").status_code == 404


def test_the_current_cycle_must_exist(org):
    h, _, here, me = org
    item = create(h, body(h, here, me)).json()["id"]
    with pytest.raises(IntegrityError, match="current_cycle"), SystemSessionLocal() as s, s.begin():
        s.execute(
            text("UPDATE compliance_items SET current_cycle_id = gen_random_uuid() WHERE id = :i"),
            {"i": item},
        )
