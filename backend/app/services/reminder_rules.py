"""When reminders are sent: the organization's schedule and per-item overrides (US-20)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select

from app.core.errors import NotFound, PermissionDenied
from app.domain.permissions import Permission, ResourceRef, is_allowed
from app.domain.reminders import ReminderRule as Schedule
from app.models import ComplianceItem, Organization, ReminderRule
from app.repositories.items import ItemRepository
from app.repositories.workspace import ReminderRuleRepository
from app.schemas.workspace import ItemReminderRuleOut, ReminderRuleOut, ReminderRuleUpdate
from app.services import audit
from app.services.context import RequestContext


def schedule_of(rule: ReminderRule | None) -> Schedule:
    if rule is None:
        return Schedule()
    return Schedule(
        offsets_days=tuple(rule.offsets_days),
        overdue_repeat_days=rule.overdue_repeat_days,
        escalate_owner_after_days=rule.escalate_owner_after_days,
    )


def _values(schedule: Schedule) -> dict[str, list[int] | int]:
    return {
        "offsets_days": list(schedule.offsets_days),
        "overdue_repeat_days": schedule.overdue_repeat_days,
        "escalate_owner_after_days": schedule.escalate_owner_after_days,
    }


class ReminderRuleService:
    def __init__(self, ctx: RequestContext) -> None:
        self.ctx = ctx
        self.rules = ReminderRuleRepository(ctx.session, ctx.organization_id)
        self.items = ItemRepository(ctx.session, ctx.organization_id)

    def get_default(self) -> ReminderRuleOut:
        return ReminderRuleOut.model_validate(_values(schedule_of(self._rule(None))))

    def update_default(self, data: ReminderRuleUpdate) -> ReminderRuleOut:
        after = self._save(None, data, action="settings.reminders_updated")
        return ReminderRuleOut.model_validate(_values(after))

    def get_for_item(self, item_id: UUID) -> ItemReminderRuleOut:
        self._item(item_id, Permission.ITEMS_READ)
        return self._item_out(item_id)

    def update_for_item(self, item_id: UUID, data: ReminderRuleUpdate) -> ItemReminderRuleOut:
        self._item(item_id, Permission.ITEMS_WRITE)
        self._save(item_id, data, action="item.reminders_updated")
        return self._item_out(item_id)

    def reset_item(self, item_id: UUID) -> ItemReminderRuleOut:
        """Follow the organization's schedule again."""
        self._item(item_id, Permission.ITEMS_WRITE)
        self._lock()
        rule = self._rule(item_id)
        if rule is not None:
            before = schedule_of(rule)
            self.ctx.session.delete(rule)
            self.ctx.session.flush()
            self._audit(
                "item.reminders_updated", item_id, before, schedule_of(self._rule(None)), item_id
            )
        return self._item_out(item_id)

    # ---------- helpers ----------
    def _rule(self, item_id: UUID | None) -> ReminderRule | None:
        return self.ctx.session.scalars(
            self.rules.query().where(ReminderRule.item_id.is_not_distinct_from(item_id))
        ).one_or_none()

    def _item_out(self, item_id: UUID) -> ItemReminderRuleOut:
        rule = self._rule(item_id)
        schedule = schedule_of(rule or self._rule(None))
        return ItemReminderRuleOut.model_validate({**_values(schedule), "custom": rule is not None})

    def _item(self, item_id: UUID, permission: Permission) -> ComplianceItem:
        item = self.items.get(item_id)
        if item is None:
            raise NotFound("Item")
        ref = ResourceRef(
            location_id=item.location_id, responsible_user_id=item.responsible_user_id
        )
        if not is_allowed(self.ctx.actor, Permission.ITEMS_READ, ref):
            raise NotFound("Item")
        if not is_allowed(self.ctx.actor, permission, ref):
            raise PermissionDenied()
        return item

    def _lock(self) -> None:
        """One change at a time, so two people saving together cannot both add a rule."""
        self.ctx.session.execute(
            select(Organization.id)
            .where(Organization.id == self.ctx.organization_id)
            .with_for_update()
        )

    def _save(self, item_id: UUID | None, data: ReminderRuleUpdate, *, action: str) -> Schedule:
        self._lock()
        rule = self._rule(item_id)
        # A new override starts as a copy of the organization's schedule.
        before = schedule_of(rule or self._rule(None))
        given = data.model_dump(exclude_none=True)
        if "offsets_days" in given:
            given["offsets_days"] = sorted(set(given["offsets_days"]), reverse=True)
        values = {**_values(before), **given}
        if rule is None:
            rule = self.rules.add(item_id=item_id, **values)
        else:
            for field, value in values.items():
                setattr(rule, field, value)
        after = schedule_of(rule)
        self._audit(action, item_id or rule.id, before, after, item_id)
        return after

    def _audit(
        self, action: str, entity_id: UUID, before: Schedule, after: Schedule, item_id: UUID | None
    ) -> None:
        changes = audit.diff(_values(before), _values(after))
        if changes:
            audit.record(
                self.ctx.session,
                organization_id=self.ctx.organization_id,
                actor_user_id=self.ctx.actor.user_id,
                action=action,
                entity_type="compliance_item" if item_id else "reminder_rule",
                entity_id=entity_id,
                changes=changes,
                ip=self.ctx.ip,
            )
