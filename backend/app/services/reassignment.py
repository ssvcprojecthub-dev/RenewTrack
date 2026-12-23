"""Hand someone's items over to other people, usually when they leave (US-05)."""

from __future__ import annotations

from collections import Counter
from uuid import UUID

from sqlalchemy import Select

from app.core.errors import AppError, ErrorCode, NotFound, PermissionDenied
from app.domain.permissions import Actor, Role, can_grant_role, can_look_after
from app.models import ComplianceItem, Location, Membership, MembershipLocation, User
from app.repositories.items import ItemRepository
from app.repositories.locations import LocationRepository
from app.repositories.workspace import MembershipLocationRepository, MembershipRepository
from app.schemas.workspace import MemberItemsOut, ReassignOut, ReassignRequest
from app.services import audit
from app.services.context import RequestContext
from app.services.references import require_locations


class ReassignmentService:
    """Archived items stay with the person who looked after them, as a record."""

    def __init__(self, ctx: RequestContext) -> None:
        self.ctx = ctx
        self.items = ItemRepository(ctx.session, ctx.organization_id)
        self.locations = LocationRepository(ctx.session, ctx.organization_id)
        self.memberships = MembershipRepository(ctx.session, ctx.organization_id)
        self.mem_locations = MembershipLocationRepository(ctx.session, ctx.organization_id)

    def items_by_location(self, member_id: UUID) -> list[MemberItemsOut]:
        member = self._load(member_id)
        rows = self.ctx.session.scalars(self._active_items(member)).all()
        counts = Counter(item.location_id for item in rows)
        locations = self.ctx.session.scalars(
            self.locations.query().where(Location.id.in_(counts)).order_by(Location.name)
        )
        return [
            MemberItemsOut(location_id=loc.id, location_name=loc.name, items=counts[loc.id])
            for loc in locations
        ]

    def reassign(self, member_id: UUID, data: ReassignRequest) -> ReassignOut:
        member = self._load(member_id)
        if not can_grant_role(self.ctx.actor.role, Role(member.role)):
            raise PermissionDenied("You cannot change a member with this role.")
        new_owner = {a.location_id: self._load(a.member_id) for a in data.assignments}
        require_locations(self.ctx, new_owner)
        for location_id, person in new_owner.items():
            self._require_suitable(person, member, location_id)

        rows = self.ctx.session.scalars(
            self._active_items(member)
            .where(ComplianceItem.location_id.in_(new_owner))
            .order_by(ComplianceItem.id)
            .with_for_update()
        ).all()
        for item in rows:
            before = {"responsible_user_id": str(item.responsible_user_id)}
            item.responsible_user_id = new_owner[item.location_id].user_id
            audit.record(
                self.ctx.session,
                organization_id=self.ctx.organization_id,
                actor_user_id=self.ctx.actor.user_id,
                action="item.updated",
                entity_type="compliance_item",
                entity_id=item.id,
                changes=audit.diff(before, {"responsible_user_id": str(item.responsible_user_id)}),
                ip=self.ctx.ip,
            )
        return ReassignOut(reassigned=len(rows))

    def _load(self, member_id: UUID) -> Membership:
        member = self.memberships.get(member_id)
        if member is None:
            raise NotFound("Member")
        return member

    def _active_items(self, member: Membership) -> Select[ComplianceItem]:
        return self.items.query().where(
            ComplianceItem.responsible_user_id == member.user_id,
            ComplianceItem.archived_at.is_(None),
        )

    def _require_suitable(self, person: Membership, leaving: Membership, location_id: UUID) -> None:
        links = self.ctx.session.scalars(
            self.mem_locations.query().where(MembershipLocation.membership_id == person.id)
        )
        candidate = Actor(
            user_id=person.user_id,
            role=Role(person.role),
            location_ids=frozenset(link.location_id for link in links),
        )
        if (
            person.id == leaving.id
            or person.status != "active"
            or not can_look_after(candidate, location_id)
        ):
            user = self.ctx.session.get(User, person.user_id)
            location = self.locations.get(location_id)
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                f"{user.name if user else 'This person'} cannot take over items at "
                f"{location.name if location else 'this location'}.",
                status_code=422,
            )
