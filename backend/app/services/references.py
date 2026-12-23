"""Check IDs sent by clients before storing them as foreign keys.

Foreign keys only prove that a row exists somewhere, and PostgreSQL does not apply RLS to
foreign key checks. Without these lookups another tenant's ID would be accepted.
"""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import or_, select

from app.core.errors import AppError, ErrorCode, NotFound
from app.domain.permissions import Actor, Role, can_look_after
from app.models import Category, Location, Membership, MembershipLocation, User
from app.repositories.locations import LocationRepository
from app.repositories.workspace import MembershipLocationRepository, MembershipRepository
from app.services.context import RequestContext


def require_locations(ctx: RequestContext, location_ids: Iterable[UUID]) -> None:
    wanted = set(location_ids)
    if not wanted:
        return
    found = LocationRepository(ctx.session, ctx.organization_id).count(Location.id.in_(wanted))
    if found != len(wanted):
        raise NotFound("Location")


def require_category(ctx: RequestContext, category_id: UUID) -> None:
    found = ctx.session.scalar(
        select(Category.id).where(
            Category.id == category_id,
            or_(
                Category.organization_id == ctx.organization_id,
                Category.organization_id.is_(None),
            ),
        )
    )
    if found is None:
        raise NotFound("Category")


def require_membership(ctx: RequestContext, membership_id: UUID) -> None:
    if MembershipRepository(ctx.session, ctx.organization_id).get(membership_id) is None:
        raise NotFound("Member")


def member_can_look_after(ctx: RequestContext, person: Membership, location_id: UUID) -> bool:
    """Whether this member could renew an item at this location if it were theirs."""
    links = ctx.session.scalars(
        MembershipLocationRepository(ctx.session, ctx.organization_id)
        .query()
        .where(MembershipLocation.membership_id == person.id)
    )
    candidate = Actor(
        user_id=person.user_id,
        role=Role(person.role),
        location_ids=frozenset(link.location_id for link in links),
    )
    return person.status == "active" and can_look_after(candidate, location_id)


def require_responsible(ctx: RequestContext, user_id: UUID, location_id: UUID) -> None:
    """The person an item is given to must be able to renew it (same rule as in US-05)."""
    person = ctx.session.scalars(
        MembershipRepository(ctx.session, ctx.organization_id)
        .query()
        .where(Membership.user_id == user_id, Membership.status == "active")
    ).one_or_none()
    if person is None:
        raise NotFound("Responsible person")
    if not member_can_look_after(ctx, person, location_id):
        user = ctx.session.get(User, user_id)
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            f"{user.name if user else 'This person'} cannot look after items at this location.",
            status_code=422,
        )
