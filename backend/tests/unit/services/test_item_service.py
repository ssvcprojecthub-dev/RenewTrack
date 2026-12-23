"""Service unit tests for editing and archiving items (US-07, RT-192). No database."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.core.errors import AppError, NotFound, PermissionDenied
from app.domain.permissions import Actor, Role
from app.domain.plans import PlanLimitExceeded
from app.models import AuditLog, ComplianceItem
from app.schemas.items import ItemUpdate, RenewRequest
from app.services.context import RequestContext
from app.services.items import ItemService

NOW = datetime(2027, 1, 15, 12, tzinfo=UTC)
HERE, ME = uuid4(), uuid4()


def setup(*, role: Role = Role.OWNER, locations=(HERE,), **changes):
    item = ComplianceItem(
        id=uuid4(),
        location_id=HERE,
        category_id=uuid4(),
        responsible_user_id=ME,
        title="Fire permit",
        cycle_type="yearly",
        current_expiry_date=date(2027, 6, 1),
        current_cycle_id=uuid4(),
        cost=Decimal("10.00"),
        tags=[],
    )
    for field, value in changes.items():
        setattr(item, field, value)
    session = MagicMock()
    session.get.return_value = SimpleNamespace(
        plan="free", timezone="UTC", default_timezone="UTC", status_thresholds=None
    )
    session.scalars.return_value.one_or_none.return_value = item
    actor = Actor(user_id=ME, role=role, location_ids=frozenset(locations))
    ctx = RequestContext(
        session=session, actor=actor, organization_id=uuid4(), membership_id=uuid4()
    )
    service = ItemService(ctx, clock=SimpleNamespace(now_utc=lambda: NOW))
    service.items = MagicMock()
    service.items.get.return_value = item
    service.items.active_count.return_value = 0
    service.cycles = MagicMock()
    service.cycles.get.return_value = SimpleNamespace(issue_date=None)

    def audited():
        added = [c.args[0] for c in session.add.call_args_list]
        return [(a.action, a.changes) for a in added if isinstance(a, AuditLog)]

    return service, item, session, audited


def test_an_edit_records_only_what_changed():
    service, item, _, audited = setup()
    service.update(item.id, ItemUpdate(title="Fire permit", cost="12.5", notes="Back door"))
    assert audited() == [
        (
            "item.updated",
            {"cost": {"from": "10.00", "to": "12.5"}, "notes": {"from": None, "to": "Back door"}},
        )
    ]


def test_an_edit_without_changes_records_nothing():
    service, item, _, audited = setup()
    service.update(item.id, ItemUpdate(title="Fire permit"))
    assert audited() == []


def test_archiving_sets_the_time_and_cancels_reminders_once():
    service, item, session, audited = setup()
    seen = service.archive(item.id)
    assert (seen.status, item.archived_at) == ("archived", NOW)
    service.archive(item.id)
    assert session.execute.call_count == 1  # the reminders
    assert audited() == [("item.archived", None)]


@pytest.mark.parametrize(("active", "allowed"), [(9, True), (10, False)])
def test_unarchiving_needs_room_in_the_plan(active, allowed):
    service, item, _, audited = setup(archived_at=NOW)
    service.items.active_count.return_value = active
    if allowed:
        assert service.unarchive(item.id).archived is False
    else:
        with pytest.raises(PlanLimitExceeded):
            service.unarchive(item.id)
    assert (item.archived_at is None, len(audited())) == (allowed, int(allowed))


def test_an_archived_item_cannot_be_renewed():
    service, item, _, audited = setup(archived_at=NOW)
    with pytest.raises(AppError, match="Unarchive it first"):
        service.renew(item.id, RenewRequest(new_expiry_date=date(2028, 6, 1)))
    assert audited() == []


@pytest.mark.parametrize(
    ("role", "locations", "responsible", "refusal"),
    [
        (Role.MANAGER, (), ME, NotFound),
        (Role.STAFF, (HERE,), uuid4(), PermissionDenied),
        (Role.VIEWER, (HERE,), ME, PermissionDenied),
    ],
)
@pytest.mark.parametrize("action", ["archive", "unarchive"])
def test_who_is_refused(role, locations, responsible, refusal, action):
    service, item, _, audited = setup(
        role=role, locations=locations, responsible_user_id=responsible
    )
    with pytest.raises(refusal):
        getattr(service, action)(item.id)
    assert audited() == []
