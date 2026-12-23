"""Items from an industry template (US-10).

Templates only suggest. People choose what applies to them and enter the dates that are on
their documents: an invented date would give reminders that nobody can trust.
"""

from __future__ import annotations

import builtins
from uuid import UUID

from sqlalchemy import func, or_, select

from app.core.clock import Clock, system_clock
from app.core.errors import NotFound, PermissionDenied
from app.domain.permissions import Permission, ResourceRef, is_allowed
from app.domain.plans import LIMITS, Plan, check_capacity
from app.domain.recurrence import CycleType
from app.models import Category, ItemTemplate, Organization, TemplateItem
from app.repositories.items import ItemRepository
from app.repositories.locations import LocationRepository
from app.schemas.items import ItemCreate
from app.schemas.workspace import (
    TemplateApplyRequest,
    TemplateApplyResponse,
    TemplateItemOut,
    TemplateOut,
)
from app.services import audit
from app.services.context import RequestContext
from app.services.items import ItemService


class TemplateService:
    def __init__(self, ctx: RequestContext, clock: Clock = system_clock) -> None:
        self.ctx = ctx
        self.clock = clock
        self.items = ItemRepository(ctx.session, ctx.organization_id)
        self.locations = LocationRepository(ctx.session, ctx.organization_id)

    def list(self) -> builtins.list[TemplateOut]:
        templates = self.ctx.session.scalars(
            select(ItemTemplate).order_by(ItemTemplate.name.asc())
        ).all()
        return [self._to_out(t) for t in templates]

    def get(self, template_id: UUID, location_id: UUID | None = None) -> TemplateOut:
        tpl = self._load(template_id)
        return self._to_out(tpl, self._titles_at(location_id) if location_id else frozenset())

    def apply(self, template_id: UUID, data: TemplateApplyRequest) -> TemplateApplyResponse:
        tpl = self._load(template_id)
        loc = self.locations.get(data.location_id)
        if loc is None:
            raise NotFound("Location")
        responsible = data.responsible_user_id or self.ctx.actor.user_id
        ref = ResourceRef(location_id=loc.id, responsible_user_id=responsible)
        if not is_allowed(self.ctx.actor, Permission.ITEMS_WRITE, ref):
            raise PermissionDenied()
        suggested = {i.id: i for i in self._items(tpl)}
        if any(chosen.template_item_id not in suggested for chosen in data.items):
            raise NotFound("Template item")
        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        check_capacity(
            LIMITS[Plan(org.plan)].max_active_items,
            self.items.active_count(),
            len(data.items),
            resource="items",
        )

        service = ItemService(self.ctx, self.clock)
        created = []
        for chosen in data.items:
            suggestion = suggested[chosen.template_item_id]
            item = service.create(
                ItemCreate(
                    title=suggestion.title,
                    category_id=self._category(suggestion.category),
                    location_id=loc.id,
                    responsible_user_id=responsible,
                    expiry_date=chosen.expiry_date,
                    cycle_type=CycleType(suggestion.default_cycle),
                    cycle_custom_days=suggestion.default_custom_days,
                    notes=suggestion.hint,
                    tags=[tpl.industry],
                )
            )
            created.append(item.id)
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="template.applied",
            entity_type="item_template",
            entity_id=tpl.id,
            changes={"created_count": len(created), "location_id": str(loc.id)},
            ip=self.ctx.ip,
        )
        return TemplateApplyResponse(created_count=len(created), item_ids=created)

    def _load(self, template_id: UUID) -> ItemTemplate:
        tpl = self.ctx.session.get(ItemTemplate, template_id)
        if tpl is None:
            raise NotFound("Template")
        return tpl

    def _items(self, tpl: ItemTemplate) -> builtins.list[TemplateItem]:
        return builtins.list(
            self.ctx.session.scalars(
                select(TemplateItem)
                .where(TemplateItem.template_id == tpl.id)
                .order_by(TemplateItem.title.asc())
            )
        )

    def _titles_at(self, location_id: UUID) -> frozenset[str]:
        """Titles of the active items there, in lower case."""
        if self.locations.get(location_id) is None or not is_allowed(
            self.ctx.actor, Permission.ITEMS_READ, ResourceRef(location_id=location_id)
        ):
            raise NotFound("Location")
        found = self.ctx.session.scalars(self.items.filtered(location_id=location_id))
        return frozenset(item.title.casefold() for item in found)

    def _category(self, name: str) -> UUID:
        """The organization's category with this name, or a new one."""
        found = self.ctx.session.scalar(
            select(Category.id)
            .where(
                or_(
                    Category.organization_id == self.ctx.organization_id,
                    Category.organization_id.is_(None),
                ),
                func.lower(Category.name) == name.lower(),
            )
            .order_by(Category.created_at)
            .limit(1)
        )
        if found is not None:
            return found
        category = Category(organization_id=self.ctx.organization_id, name=name)
        self.ctx.session.add(category)
        self.ctx.session.flush()
        return category.id

    def _to_out(self, tpl: ItemTemplate, titles: frozenset[str] = frozenset()) -> TemplateOut:
        return TemplateOut(
            id=tpl.id,
            industry=tpl.industry,
            name=tpl.name,
            description=tpl.description,
            items=[
                TemplateItemOut(
                    id=i.id,
                    title=i.title,
                    category=i.category,
                    default_cycle=i.default_cycle,
                    default_custom_days=i.default_custom_days,
                    hint=i.hint,
                    already_there=i.title.casefold() in titles,
                )
                for i in self._items(tpl)
            ],
        )
