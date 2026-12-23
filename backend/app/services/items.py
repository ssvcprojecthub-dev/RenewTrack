"""Compliance item use cases (US-06, US-07, US-09, US-17)."""

from __future__ import annotations

import builtins
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Select, or_, select, update

from app.core.clock import Clock, local_today, system_clock
from app.core.errors import AppError, ErrorCode, NotFound, PermissionDenied
from app.domain.permissions import Permission, ResourceRef, Scope, is_allowed, scope_for
from app.domain.plans import LIMITS, Plan, check_capacity
from app.domain.recurrence import CycleType, next_expiry
from app.domain.status import (
    ItemStatus,
    compute_status,
    days_until_expiry,
    expiry_range,
    parse_status_thresholds,
)
from app.models import (
    Category,
    ComplianceItem,
    ItemCycle,
    Location,
    Organization,
    ReminderLog,
    User,
)
from app.repositories.items import CycleRepository, ExpiryWindow, ItemRepository
from app.repositories.locations import LocationRepository
from app.repositories.workspace import NotificationRepository
from app.schemas.items import (
    ItemCreate,
    ItemFilterQuery,
    ItemListQuery,
    ItemOut,
    ItemUpdate,
    RenewRequest,
)
from app.schemas.workspace import CategoryCreate, CategoryOut, ItemCycleOut, ItemDetailOut
from app.services import audit
from app.services.context import RequestContext
from app.services.references import require_category, require_responsible

_EDITABLE = (
    "title",
    "category_id",
    "responsible_user_id",
    "cycle_type",
    "cycle_custom_days",
    "issuing_authority",
    "reference_number",
    "cost",
    "notes",
    "tags",
)


def _audited(item: ComplianceItem) -> dict[str, Any]:
    """Everything that can be edited, in a form that fits in the audit log."""
    values = {field: getattr(item, field) for field in _EDITABLE}
    return {
        field: str(value) if isinstance(value, UUID | Decimal) else value
        for field, value in values.items()
    }


def _dates(cycle: ItemCycle | None) -> dict[str, str | None]:
    if cycle is None:
        return {"issue_date": None, "expiry_date": None}
    issued = cycle.issue_date.isoformat() if cycle.issue_date else None
    return {"issue_date": issued, "expiry_date": cycle.expiry_date.isoformat()}


class ItemService:
    def __init__(self, ctx: RequestContext, clock: Clock = system_clock) -> None:
        self.ctx = ctx
        self.clock = clock
        self.items = ItemRepository(ctx.session, ctx.organization_id)
        self.cycles = CycleRepository(ctx.session, ctx.organization_id)
        self.notifications = NotificationRepository(ctx.session, ctx.organization_id)
        self.locations = LocationRepository(ctx.session, ctx.organization_id)

    # ---------- queries ----------
    def list(self, q: ItemListQuery) -> tuple[list[ItemOut], int]:
        rows, total = self.items.list(self.matching(q), page=q.page, page_size=q.page_size)
        # One query for all of them, not one for each row.
        places = {
            loc.id: loc
            for loc in self.ctx.session.scalars(
                self.locations.query().where(Location.id.in_({r.location_id for r in rows}))
            )
        }
        org = self._organization()
        return [self._to_out(r, org, places.get(r.location_id)) for r in rows], total

    def matching(
        self, q: ItemFilterQuery, permission: Permission = Permission.ITEMS_READ
    ) -> Select[ComplianceItem]:
        """The items that match these filters, where the user has this permission (US-17)."""
        scope = scope_for(self.ctx.actor.role, permission)
        if scope is None:
            raise PermissionDenied()
        by_date = q.status is not None and q.status is not ItemStatus.ARCHIVED
        return self.items.filtered(
            location_ids=self.ctx.actor.location_ids,
            restrict_to_locations=scope is not Scope.ALL,
            location_id=q.location_id,
            category_id=q.category_id,
            responsible_user_id=q.responsible_user_id,
            expiry_from=q.expiry_from,
            expiry_to=q.expiry_to,
            expiry_windows=self._windows(q.status) if q.status and by_date else None,
            q=q.q,
            include_archived=q.include_archived and not by_date,
            only_archived=q.status is ItemStatus.ARCHIVED,
            sort=q.sort,
        )

    def _windows(self, status: ItemStatus) -> builtins.list[ExpiryWindow]:
        """The expiry dates with this status. "Today" depends on each location's time zone."""
        thresholds = parse_status_thresholds(self._organization().status_thresholds)
        places: dict[date, set[UUID]] = defaultdict(set)
        for loc in self.ctx.session.scalars(self.locations.query()):
            places[local_today(self.clock, loc.timezone)].add(loc.id)
        return [
            ExpiryWindow(
                *expiry_range(status, today, thresholds),
                location_ids=frozenset(ids) if len(places) > 1 else None,
            )
            for today, ids in places.items()
        ]

    def get(self, item_id: UUID) -> ItemDetailOut:
        item = self._load_readable(item_id)
        return self._to_detail(item)

    def list_categories(self) -> builtins.list[CategoryOut]:
        rows = self.ctx.session.scalars(
            select(Category)
            .where(
                or_(
                    Category.organization_id == self.ctx.organization_id,
                    Category.organization_id.is_(None),
                )
            )
            .order_by(Category.name.asc())
        ).all()
        return [
            CategoryOut(id=c.id, name=c.name, is_custom=c.organization_id is not None) for c in rows
        ]

    def create_category(self, data: CategoryCreate) -> CategoryOut:
        cat = Category(organization_id=self.ctx.organization_id, name=data.name)
        self.ctx.session.add(cat)
        self.ctx.session.flush()
        return CategoryOut(id=cat.id, name=cat.name, is_custom=True)

    def history(self, item_id: UUID) -> builtins.list[ItemCycleOut]:
        item = self._load_readable(item_id)
        rows = self.ctx.session.scalars(
            self.cycles.query()
            .where(ItemCycle.item_id == item.id)
            # Not by expiry date: a corrected date may be earlier than the one it replaces.
            .order_by(ItemCycle.is_current.desc(), ItemCycle.renewed_at.desc())
        ).all()
        renewers = {c.renewed_by for c in rows if c.renewed_by}
        names = {
            u.id: u.name
            for u in self.ctx.session.scalars(select(User).where(User.id.in_(renewers)))
        }
        return [
            ItemCycleOut(
                id=c.id,
                issue_date=c.issue_date,
                expiry_date=c.expiry_date,
                is_current=c.is_current,
                renewed_at=c.renewed_at,
                renewed_by=c.renewed_by,
                renewed_by_name=names.get(c.renewed_by) if c.renewed_by else None,
                created_at=c.created_at,
            )
            for c in rows
        ]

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
        require_category(self.ctx, data.category_id)
        require_responsible(self.ctx, data.responsible_user_id, data.location_id)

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

    def update(self, item_id: UUID, data: ItemUpdate) -> ItemDetailOut:
        item = self._load_readable(item_id)
        if not is_allowed(self.ctx.actor, Permission.ITEMS_WRITE, self._ref(item)):
            raise PermissionDenied()
        if data.category_id is not None:
            require_category(self.ctx, data.category_id)
        # An item may stay with someone who was deactivated, but not be given to them.
        if data.responsible_user_id not in (None, item.responsible_user_id):
            # As when creating: staff may not give items to others.
            given = ResourceRef(
                location_id=item.location_id, responsible_user_id=data.responsible_user_id
            )
            if not is_allowed(self.ctx.actor, Permission.ITEMS_WRITE, given):
                raise PermissionDenied()
            require_responsible(self.ctx, data.responsible_user_id, item.location_id)
        before = _audited(item)
        for field in _EDITABLE:
            if field in data.model_fields_set:
                setattr(item, field, getattr(data, field))
        if item.cycle_type != CycleType.CUSTOM:
            item.cycle_custom_days = None
        elif item.cycle_custom_days is None:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Enter the number of days for a custom cycle.",
                status_code=422,
            )
        changes = audit.diff(before, _audited(item))
        if "responsible_user_id" in changes:
            self.notifications.settle(item.id, self.clock.now_utc(), kinds=["reminder"])
        if changes:
            audit.record(
                self.ctx.session,
                organization_id=self.ctx.organization_id,
                actor_user_id=self.ctx.actor.user_id,
                action="item.updated",
                entity_type="compliance_item",
                entity_id=item.id,
                changes=changes,
                ip=self.ctx.ip,
            )
        return self._to_detail(item)

    def archive(self, item_id: UUID) -> ItemDetailOut:
        item = self._load_readable(item_id)
        if not is_allowed(self.ctx.actor, Permission.ITEMS_WRITE, self._ref(item)):
            raise PermissionDenied()
        if item.archived_at is None:
            item.archived_at = self.clock.now_utc()
            if item.current_cycle_id:
                self._cancel_reminders(item.current_cycle_id)
            self.notifications.settle(item.id, item.archived_at)
            audit.record(
                self.ctx.session,
                organization_id=self.ctx.organization_id,
                actor_user_id=self.ctx.actor.user_id,
                action="item.archived",
                entity_type="compliance_item",
                entity_id=item.id,
                ip=self.ctx.ip,
            )
        return self._to_detail(item)

    def unarchive(self, item_id: UUID) -> ItemDetailOut:
        item = self._load_readable(item_id)
        if not is_allowed(self.ctx.actor, Permission.ITEMS_WRITE, self._ref(item)):
            raise PermissionDenied()
        if item.archived_at is not None:
            org = self.ctx.session.get(Organization, self.ctx.organization_id)
            if org is None:
                raise NotFound("Organization")
            check_capacity(
                LIMITS[Plan(org.plan)].max_active_items,
                self.items.active_count(),
                resource="items",
            )
            item.archived_at = None
            audit.record(
                self.ctx.session,
                organization_id=self.ctx.organization_id,
                actor_user_id=self.ctx.actor.user_id,
                action="item.unarchived",
                entity_type="compliance_item",
                entity_id=item.id,
                ip=self.ctx.ip,
            )
        return self._to_detail(item)

    def renew(self, item_id: UUID, data: RenewRequest) -> ItemOut:
        """US-09: close current cycle, open a new one, cancel old reminders — one transaction."""
        item = self._lock_to_renew(item_id)
        if item.archived_at is not None:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Archived items can't be renewed. Unarchive it first.",
                status_code=422,
            )
        # The same date is always refused, so sending a renewal twice cannot renew twice.
        if data.new_expiry_date == item.current_expiry_date or (
            data.new_expiry_date < item.current_expiry_date and not data.confirm_earlier_date
        ):
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "The new expiry date must be after the current expiry date.",
                status_code=422,
            )

        old = self.cycles.get(item.current_cycle_id) if item.current_cycle_id else None
        if old:
            old.is_current = False
            old.renewed_at = self.clock.now_utc()
            old.renewed_by = self.ctx.actor.user_id
            self._cancel_reminders(old.id)
            self.ctx.session.flush()

        new = self.cycles.add(
            item_id=item.id,
            issue_date=data.issue_date,
            expiry_date=data.new_expiry_date,
            is_current=True,
        )
        self.notifications.settle(item.id, self.clock.now_utc())
        item.current_cycle_id = new.id
        item.current_expiry_date = data.new_expiry_date
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="item.renewed",
            entity_type="compliance_item",
            entity_id=item.id,
            changes=audit.diff(_dates(old), _dates(new)),
            ip=self.ctx.ip,
        )
        return self._to_out(item)

    def acknowledge(self, item_id: UUID) -> ItemDetailOut:
        """US-23: someone is working on an overdue renewal. Only the first time counts, so
        the escalation to the owners cannot be put off again and again."""
        item = self._lock_to_renew(item_id)
        if self._to_out(item).status is not ItemStatus.EXPIRED:
            raise AppError(ErrorCode.VALIDATION_ERROR, "This item is not overdue.", status_code=422)
        cycle = self.cycles.get(item.current_cycle_id) if item.current_cycle_id else None
        if cycle and cycle.acknowledged_at is None:
            cycle.acknowledged_at = self.clock.now_utc()
            cycle.acknowledged_by = self.ctx.actor.user_id
            audit.record(
                self.ctx.session,
                organization_id=self.ctx.organization_id,
                actor_user_id=self.ctx.actor.user_id,
                action="item.acknowledged",
                entity_type="compliance_item",
                entity_id=item.id,
                ip=self.ctx.ip,
            )
        return self._to_detail(item)

    # ---------- helpers ----------
    def _lock_to_renew(self, item_id: UUID) -> ComplianceItem:
        item = self.ctx.session.scalars(
            self.items.query().where(ComplianceItem.id == item_id).with_for_update()
        ).one_or_none()
        if item is None or not self._can_read(item):
            raise NotFound("Item")
        if not is_allowed(self.ctx.actor, Permission.ITEMS_RENEW, self._ref(item)):
            raise PermissionDenied()
        return item

    def _cancel_reminders(self, cycle_id: UUID) -> None:
        self.ctx.session.execute(
            update(ReminderLog)
            .where(
                ReminderLog.organization_id == self.ctx.organization_id,
                ReminderLog.cycle_id == cycle_id,
                ReminderLog.status == "pending",
            )
            .values(status="cancelled")
        )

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

    def _organization(self) -> Organization:
        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        return org

    def _to_out(
        self,
        item: ComplianceItem,
        org: Organization | None = None,
        loc: Location | None = None,
    ) -> ItemOut:
        org = org or self._organization()
        loc = loc or self.ctx.session.get(Location, item.location_id)
        tz = loc.timezone if loc else org.default_timezone
        today = local_today(self.clock, tz)
        thresholds = parse_status_thresholds(org.status_thresholds)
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

    def _to_detail(self, item: ComplianceItem) -> ItemDetailOut:
        base = self._to_out(item)
        cycle = self.cycles.get(item.current_cycle_id) if item.current_cycle_id else None
        helper = (
            self.ctx.session.get(User, cycle.acknowledged_by)
            if cycle and cycle.acknowledged_by
            else None
        )
        return ItemDetailOut(
            id=base.id,
            title=base.title,
            location_id=base.location_id,
            category_id=base.category_id,
            responsible_user_id=base.responsible_user_id,
            expiry_date=base.expiry_date,
            issue_date=cycle.issue_date if cycle else None,
            cycle_type=base.cycle_type,
            cycle_custom_days=item.cycle_custom_days,
            suggested_next_expiry=next_expiry(
                base.expiry_date, base.cycle_type, item.cycle_custom_days
            ),
            status=base.status,
            days_until_expiry=base.days_until_expiry,
            issuing_authority=base.issuing_authority,
            reference_number=base.reference_number,
            cost=item.cost,
            notes=item.notes,
            tags=base.tags,
            archived=base.archived,
            archived_at=item.archived_at,
            acknowledged_at=cycle.acknowledged_at if cycle else None,
            acknowledged_by_name=helper.name if helper else None,
        )
