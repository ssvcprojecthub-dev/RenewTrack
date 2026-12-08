"""Compliance item use cases (US-06, US-07, US-09, US-17)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import update

from app.core.clock import Clock, local_today, system_clock
from app.core.errors import NotFound, PermissionDenied
from app.domain.permissions import Permission, ResourceRef, Scope, is_allowed, scope_for
from app.domain.plans import LIMITS, Plan, check_capacity
from app.domain.status import StatusThresholds, compute_status, days_until_expiry
from app.models import ComplianceItem, Location, Organization, ReminderLog
from app.repositories.items import CycleRepository, ItemRepository
from app.repositories.locations import LocationRepository
from app.schemas.items import ItemCreate, ItemListQuery, ItemOut, RenewRequest
from app.services import audit
from app.services.context import RequestContext


class ItemService:
    def __init__(self, ctx: RequestContext, clock: Clock = system_clock) -> None:
        self.ctx = ctx
        self.clock = clock
        self.items = ItemRepository(ctx.session, ctx.organization_id)
        self.cycles = CycleRepository(ctx.session, ctx.organization_id)
        self.locations = LocationRepository(ctx.session, ctx.organization_id)

    # ---------- queries ----------
    def list(self, q: ItemListQuery) -> tuple[list[ItemOut], int]:
        scope = scope_for(self.ctx.actor.role, Permission.ITEMS_READ)
        if scope is None:
            raise PermissionDenied()
        stmt = self.items.filtered(
            location_ids=self.ctx.actor.location_ids,
            restrict_to_locations=scope is not Scope.ALL,
            location_id=q.location_id,
            category_id=q.category_id,
            responsible_user_id=q.responsible_user_id,
            expiry_from=q.expiry_from,
            expiry_to=q.expiry_to,
            q=q.q,
            include_archived=q.include_archived,
        )
        rows, total = self.items.list(stmt, page=q.page, page_size=q.page_size)
        out = [self._to_out(r) for r in rows]
        # NOTE: status filtering is done in SQL in the full implementation
        # (derived from current_expiry_date vs local date); kept simple here.
        if q.status:
            out = [o for o in out if o.status == q.status]
        return out, total

    def get(self, item_id: UUID) -> ItemOut:
        item = self._load_readable(item_id)
        return self._to_out(item)

    # ---------- commands ----------
    def create(self, data: ItemCreate) -> ItemOut:
        if not is_allowed(
            self.ctx.actor,
            Permission.ITEMS_WRITE,
            ResourceRef(location_id=data.location_id, responsible_user_id=data.responsible_user_id),
        ):
            raise PermissionDenied()
        if self.locations.get(data.location_id) is None:
            raise NotFound("Location")

        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        check_capacity(
            LIMITS[Plan(org.plan)].max_active_items, self.items.active_count(), resource="items"
        )

        item = self.items.add(
            location_id=data.location_id,
            category_id=data.category_id,
            responsible_user_id=data.responsible_user_id,
            title=data.title,
            issuing_authority=data.issuing_authority,
            reference_number=data.reference_number,
            cycle_type=data.cycle_type,
            cycle_custom_days=data.cycle_custom_days,
            current_expiry_date=data.expiry_date,
            cost=data.cost,
            notes=data.notes,
            tags=data.tags,
        )
        cycle = self.cycles.add(
            item_id=item.id,
            issue_date=data.issue_date,
            expiry_date=data.expiry_date,
            is_current=True,
        )
        item.current_cycle_id = cycle.id
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="item.created",
            entity_type="compliance_item",
            entity_id=item.id,
            changes={"title": data.title, "expiry_date": data.expiry_date.isoformat()},
            ip=self.ctx.ip,
        )
        return self._to_out(item)

    def renew(self, item_id: UUID, data: RenewRequest) -> ItemOut:
        """US-09: close current cycle, open a new one, cancel old reminders — one transaction."""
        item = self.ctx.session.scalars(
            self.items.query().where(ComplianceItem.id == item_id).with_for_update()
        ).one_or_none()
        if item is None or not self._can_read(item):
            raise NotFound("Item")
        if not is_allowed(self.ctx.actor, Permission.ITEMS_RENEW, self._ref(item)):
            raise PermissionDenied()

        old = self.cycles.get(item.current_cycle_id) if item.current_cycle_id else None
        now = datetime.now(UTC)
        if old:
            old.is_current = False
            old.renewed_at = now
            old.renewed_by = self.ctx.actor.user_id
            self.ctx.session.execute(
                update(ReminderLog)
                .where(
                    ReminderLog.organization_id == self.ctx.organization_id,
                    ReminderLog.cycle_id == old.id,
                    ReminderLog.status == "pending",
                )
                .values(status="cancelled")
            )
            self.ctx.session.flush()

        new = self.cycles.add(
            item_id=item.id,
            issue_date=data.issue_date,
            expiry_date=data.new_expiry_date,
            is_current=True,
        )
        item.current_cycle_id = new.id
        item.current_expiry_date = data.new_expiry_date
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="item.renewed",
            entity_type="compliance_item",
            entity_id=item.id,
            changes={
                "expiry_date": {
                    "from": old.expiry_date.isoformat() if old else None,
                    "to": data.new_expiry_date.isoformat(),
                }
            },
            ip=self.ctx.ip,
        )
        return self._to_out(item)

    # ---------- helpers ----------
    def _ref(self, item: ComplianceItem) -> ResourceRef:
        return ResourceRef(
            location_id=item.location_id, responsible_user_id=item.responsible_user_id
        )

    def _can_read(self, item: ComplianceItem) -> bool:
        return is_allowed(self.ctx.actor, Permission.ITEMS_READ, self._ref(item))

    def _load_readable(self, item_id: UUID) -> ComplianceItem:
        item = self.items.get(item_id)
        # 404 (not 403) for unreadable items: never reveal existence across scopes/tenants.
        if item is None or not self._can_read(item):
            raise NotFound("Item")
        return item

    def _to_out(self, item: ComplianceItem) -> ItemOut:
        loc = self.ctx.session.get(Location, item.location_id)
        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        tz = loc.timezone if loc else org.default_timezone
        today = local_today(self.clock, tz)
        thresholds = (
            StatusThresholds(**org.status_thresholds)
            if org.status_thresholds
            else StatusThresholds()
        )
        status = compute_status(
            item.current_expiry_date,
            today,
            archived=item.archived_at is not None,
            thresholds=thresholds,
        )
        return ItemOut(
            id=item.id,
            title=item.title,
            location_id=item.location_id,
            category_id=item.category_id,
            responsible_user_id=item.responsible_user_id,
            expiry_date=item.current_expiry_date,
            cycle_type=item.cycle_type,
            status=status,
            days_until_expiry=days_until_expiry(item.current_expiry_date, today),
            issuing_authority=item.issuing_authority,
            reference_number=item.reference_number,
            tags=item.tags or [],
            archived=item.archived_at is not None,
        )
