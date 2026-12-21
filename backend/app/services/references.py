"""Check IDs sent by clients before storing them as foreign keys.

Foreign keys only prove that a row exists somewhere, and PostgreSQL does not apply RLS to
foreign key checks. Without these lookups another tenant's ID would be accepted.
"""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import or_, select

from app.core.errors import NotFound
from app.models import Category, Location, Membership
from app.repositories.locations import LocationRepository
from app.repositories.workspace import MembershipRepository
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


def require_active_user(ctx: RequestContext, user_id: UUID) -> None:
    found = MembershipRepository(ctx.session, ctx.organization_id).count(
        Membership.user_id == user_id, Membership.status == "active"
    )
    if not found:
        raise NotFound("Responsible person")
