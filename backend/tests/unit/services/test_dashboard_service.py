"""Service unit tests for DashboardService (RT-252, RT-253, RT-256)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest

from app.core.errors import NotFound, PermissionDenied
from app.domain.permissions import Actor, Role
from app.schemas.dashboard import StatusThresholdsUpdate
from app.services.context import RequestContext
from app.services.dashboard import DashboardService

ORG_ID = uuid4()
USER_ID = uuid4()
MEM_ID = uuid4()
LOC_UTC = uuid4()
LOC_IST = uuid4()


class FixedClock:
    def __init__(self, now: datetime) -> None:
        self._now = now

    def now_utc(self) -> datetime:
        return self._now


def _ctx(
    *,
    role: Role = Role.OWNER,
    location_ids: frozenset[UUID] = frozenset({LOC_UTC, LOC_IST}),
    org: SimpleNamespace | None = None,
) -> tuple[RequestContext, MagicMock]:
    session = MagicMock()
    session.get.return_value = org
    ctx = RequestContext(
        session=session,
        organization_id=ORG_ID,
        membership_id=MEM_ID,
        actor=Actor(user_id=USER_ID, role=role, location_ids=location_ids),
        ip="127.0.0.1",
    )
    return ctx, session


def _make_org(thresholds: dict[str, int] | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        id=ORG_ID,
        default_timezone="UTC",
        status_thresholds=thresholds or {"expiring_7": 7, "expiring_30": 30, "expiring_90": 90},
    )


def _loc(loc_id: UUID, name: str, tz: str) -> SimpleNamespace:
    return SimpleNamespace(id=loc_id, organization_id=ORG_ID, name=name, timezone=tz)


def _item(loc_id: UUID, expiry: date, *, archived: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        organization_id=ORG_ID,
        location_id=loc_id,
        current_expiry_date=expiry,
        archived_at=datetime(2027, 1, 1, tzinfo=UTC) if archived else None,
    )


def test_summary_aggregates_per_location_using_location_timezone() -> None:
    # At 2027-03-01 20:00 UTC:
    # - UTC local date is 2027-03-01
    # - Asia/Kolkata (UTC+05:30) local date is 2027-03-02!
    # An item expiring 2027-03-01 is expiring_7 (days=0) in UTC, but expired (days=-1) in IST.
    clock = FixedClock(datetime(2027, 3, 1, 20, 0, tzinfo=UTC))
    org = _make_org()
    ctx, _ = _ctx(role=Role.OWNER, org=org)

    svc = DashboardService(ctx, clock=clock)
    svc.locations = MagicMock()
    svc.items = MagicMock()
    svc.locations.list_scoped.return_value = [
        _loc(LOC_IST, "Mumbai Clinic", "Asia/Kolkata"),
        _loc(LOC_UTC, "London Office", "UTC"),
    ]
    svc.items.list_for_summary.return_value = [
        _item(LOC_UTC, date(2027, 3, 1)),  # expiring_7 in UTC
        _item(LOC_IST, date(2027, 3, 1)),  # expired in IST
        _item(LOC_IST, date(2027, 6, 15)),  # healthy in IST (>90 days)
        _item(LOC_UTC, date(2027, 1, 1), archived=True),  # archived
    ]

    result = svc.summary()
    assert result.totals.expired == 1
    assert result.totals.expiring_7 == 1
    assert result.totals.healthy == 1
    assert result.totals.archived == 1
    assert result.total_active == 3
    assert [loc.location_name for loc in result.locations] == ["Mumbai Clinic", "London Office"]
    assert result.locations[0].counts.expired == 1
    assert result.locations[1].counts.expiring_7 == 1
    assert result.locations[1].counts.archived == 1


def test_summary_restricts_location_scoped_roles_and_hides_unassigned_location() -> None:
    clock = FixedClock(datetime(2027, 3, 1, 12, 0, tzinfo=UTC))
    org = _make_org()
    ctx, _ = _ctx(role=Role.MANAGER, location_ids=frozenset({LOC_UTC}), org=org)

    svc = DashboardService(ctx, clock=clock)
    svc.locations = MagicMock()
    svc.items = MagicMock()
    # Location exists in org, but manager is not assigned to LOC_IST -> 404 NotFound
    svc.locations.get.return_value = _loc(LOC_IST, "Mumbai Clinic", "Asia/Kolkata")

    with pytest.raises(NotFound):
        svc.summary(location_id=LOC_IST)

    # Assigned location succeeds and passes restrict_to_locations=True
    svc.locations.get.return_value = _loc(LOC_UTC, "London Office", "UTC")
    svc.locations.list_scoped.return_value = [_loc(LOC_UTC, "London Office", "UTC")]
    svc.items.list_for_summary.return_value = [_item(LOC_UTC, date(2027, 3, 5))]

    res = svc.summary(location_id=LOC_UTC)
    assert res.totals.expiring_7 == 1
    svc.locations.list_scoped.assert_called_once_with(
        location_ids=frozenset({LOC_UTC}),
        restrict_to_locations=True,
        location_id=LOC_UTC,
    )


def test_update_thresholds_owner_only_and_audits() -> None:
    org = _make_org()
    owner_ctx, session = _ctx(role=Role.OWNER, org=org)
    svc = DashboardService(owner_ctx)

    out = svc.update_thresholds(
        StatusThresholdsUpdate(expiring_7=14, expiring_30=45, expiring_90=120)
    )
    assert out.expiring_7 == 14
    assert org.status_thresholds == {"expiring_7": 14, "expiring_30": 45, "expiring_90": 120}
    assert session.add.called

    admin_ctx, _ = _ctx(role=Role.ADMIN, org=org)
    with pytest.raises(PermissionDenied):
        DashboardService(admin_ctx).update_thresholds(
            StatusThresholdsUpdate(expiring_7=10, expiring_30=30, expiring_90=90)
        )
