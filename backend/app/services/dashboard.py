"""Dashboard aggregation & org status threshold use cases (US-16)."""

from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from app.core.clock import Clock, local_today, system_clock
from app.core.errors import NotFound, PermissionDenied
from app.domain.permissions import Permission, Scope, is_allowed, scope_for
from app.domain.status import (
    StatusCounts,
    count_item_statuses,
    parse_status_thresholds,
)
from app.models import ComplianceItem, Organization
from app.repositories.items import ItemRepository
from app.repositories.locations import LocationRepository
from app.schemas.dashboard import (
    DashboardSummaryOut,
    LocationSummaryOut,
    StatusCountsOut,
    StatusThresholdsOut,
    StatusThresholdsUpdate,
)
from app.services import audit
from app.services.context import RequestContext


def _counts_to_out(counts: StatusCounts) -> StatusCountsOut:
    return StatusCountsOut(
        expired=counts.expired,
        expiring_7=counts.expiring_7,
        expiring_30=counts.expiring_30,
        expiring_90=counts.expiring_90,
        healthy=counts.healthy,
        archived=counts.archived,
    )


class DashboardService:
    def __init__(self, ctx: RequestContext, clock: Clock = system_clock) -> None:
        self.ctx = ctx
        self.clock = clock
        self.items = ItemRepository(ctx.session, ctx.organization_id)
        self.locations = LocationRepository(ctx.session, ctx.organization_id)

    def summary(
        self, *, location_id: UUID | None = None, mine: bool = False
    ) -> DashboardSummaryOut:
        scope = scope_for(self.ctx.actor.role, Permission.ITEMS_READ)
        if scope is None:
            raise PermissionDenied()

        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")

        restrict = scope is not Scope.ALL
        if location_id is not None:
            loc = self.locations.get(location_id)
            if loc is None or (restrict and location_id not in self.ctx.actor.location_ids):
                raise NotFound("Location")

        thresholds = parse_status_thresholds(org.status_thresholds)
        locations = self.locations.list_scoped(
            location_ids=self.ctx.actor.location_ids,
            restrict_to_locations=restrict,
            location_id=location_id,
        )
        items = self.items.list_for_summary(
            location_ids=self.ctx.actor.location_ids,
            restrict_to_locations=restrict,
            location_id=location_id,
            responsible_user_id=self.ctx.actor.user_id if mine else None,
        )

        by_location: dict[UUID, list[ComplianceItem]] = defaultdict(list)
        for item in items:
            by_location[item.location_id].append(item)

        totals = StatusCounts()
        location_rows: list[LocationSummaryOut] = []
        for loc in locations:
            tz = loc.timezone or org.default_timezone
            today = local_today(self.clock, tz)
            loc_items = by_location.get(loc.id, [])
            counts = count_item_statuses(
                ((it.current_expiry_date, today, it.archived_at is not None) for it in loc_items),
                thresholds=thresholds,
            )
            totals = totals + counts
            location_rows.append(
                LocationSummaryOut(
                    location_id=loc.id,
                    location_name=loc.name,
                    timezone=tz,
                    counts=_counts_to_out(counts),
                    total_active=counts.total_active,
                )
            )

        return DashboardSummaryOut(
            totals=_counts_to_out(totals),
            total_active=totals.total_active,
            thresholds=StatusThresholdsOut(
                expiring_7=thresholds.expiring_7,
                expiring_30=thresholds.expiring_30,
                expiring_90=thresholds.expiring_90,
            ),
            locations=location_rows,
        )

    def update_thresholds(self, body: StatusThresholdsUpdate) -> StatusThresholdsOut:
        if not is_allowed(self.ctx.actor, Permission.ORG_MANAGE):
            raise PermissionDenied()

        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")

        previous = dict(org.status_thresholds or {})
        updated = {
            "expiring_7": body.expiring_7,
            "expiring_30": body.expiring_30,
            "expiring_90": body.expiring_90,
        }
        org.status_thresholds = updated
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="org.status_thresholds_updated",
            entity_type="organization",
            entity_id=org.id,
            changes={"from": previous, "to": updated},
            ip=self.ctx.ip,
        )
        return StatusThresholdsOut(**updated)
