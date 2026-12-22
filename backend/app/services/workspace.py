"""Workspace services: locations, org/members/invites, templates, dashboard, calendar,
notifications, settings, audit log."""

from __future__ import annotations

import calendar as pycalendar
import contextlib
from collections import defaultdict
from dataclasses import asdict
from datetime import UTC, date, timedelta
from typing import cast
from uuid import UUID
from zoneinfo import ZoneInfoNotFoundError

from sqlalchemy import CursorResult, delete, or_, select, update
from sqlalchemy.orm import Session

from app.core.clock import Clock, local_today, normalize_timezone, system_clock
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode, NotFound, PermissionDenied
from app.core.security import generate_opaque_token, hash_opaque_token, hash_password
from app.db.session import bind_tenant
from app.domain.permissions import (
    MATRIX,
    Permission,
    ResourceRef,
    Role,
    Scope,
    can_grant_role,
    is_allowed,
    scope_for,
)
from app.domain.plans import LIMITS, Plan, check_capacity
from app.domain.status import StatusThresholds, compute_status
from app.integrations.email import OutgoingEmail, TransientEmailError, get_email_sender
from app.models import (
    AuditLog,
    Category,
    ComplianceItem,
    Invitation,
    ItemTemplate,
    Location,
    Membership,
    MembershipLocation,
    Notification,
    Organization,
    RefreshToken,
    ReminderRule,
    TemplateItem,
    User,
)
from app.repositories import auth as auth_repo
from app.repositories.items import CycleRepository, ItemRepository
from app.repositories.locations import LocationRepository
from app.repositories.workspace import (
    AuditLogRepository,
    InvitationRepository,
    MembershipLocationRepository,
    MembershipRepository,
    NotificationRepository,
    ReminderRuleRepository,
)
from app.schemas.workspace import (
    AuditLogOut,
    AuditLogQuery,
    CalendarDayOut,
    CalendarOut,
    DashboardSummaryOut,
    InviteAcceptRequest,
    InviteCreate,
    InviteOut,
    InvitePreviewOut,
    LocationCreate,
    LocationOut,
    LocationUpdate,
    MemberOut,
    MemberUpdate,
    MeOut,
    NotificationListOut,
    NotificationOut,
    OrganizationOut,
    OrganizationUpdate,
    ReminderRuleOut,
    ReminderRuleUpdate,
    TemplateApplyRequest,
    TemplateApplyResponse,
    TemplateItemOut,
    TemplateOut,
)
from app.services import audit
from app.services.context import RequestContext
from app.services.references import (
    require_active_user,
    require_locations,
    require_membership,
)


def _validate_tz(tz: str) -> str:
    try:
        return normalize_timezone(tz)
    except ZoneInfoNotFoundError as exc:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Invalid timezone identifier",
            status_code=422,
        ) from exc


def _merge_thresholds(current: dict[str, int] | None, changes: dict[str, int]) -> dict[str, int]:
    """Validate before saving: every item read builds StatusThresholds from this value."""
    try:
        merged = StatusThresholds(**{**(current or {}), **changes})
    except (TypeError, ValueError) as exc:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Status thresholds must satisfy 0 <= expiring_7 < expiring_30 < expiring_90.",
            status_code=422,
        ) from exc
    return asdict(merged)


# ---------- Locations (US-04) ----------


class LocationService:
    def __init__(self, ctx: RequestContext) -> None:
        self.ctx = ctx
        self.repo = LocationRepository(ctx.session, ctx.organization_id)
        self.items = ItemRepository(ctx.session, ctx.organization_id)

    def list(self) -> list[LocationOut]:
        stmt = self.repo.query().order_by(Location.name.asc(), Location.id)
        scope = scope_for(self.ctx.actor.role, Permission.ITEMS_READ)
        if scope is not Scope.ALL:
            stmt = stmt.where(Location.id.in_(self.ctx.actor.location_ids))
        rows = self.ctx.session.scalars(stmt).all()
        return [self._to_out(r) for r in rows]

    def create(self, data: LocationCreate) -> LocationOut:
        timezone = _validate_tz(data.timezone)
        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        check_capacity(
            LIMITS[Plan(org.plan)].max_locations,
            self.repo.count(),
            resource="locations",
        )
        if data.manager_membership_id is not None:
            require_membership(self.ctx, data.manager_membership_id)
        loc = self.repo.add(
            name=data.name,
            address=data.address,
            timezone=timezone,
            manager_membership_id=data.manager_membership_id,
        )
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="location.created",
            entity_type="location",
            entity_id=loc.id,
            changes={"name": data.name, "timezone": timezone},
            ip=self.ctx.ip,
        )
        return self._to_out(loc)

    def update(self, location_id: UUID, data: LocationUpdate) -> LocationOut:
        loc = self.repo.get(location_id)
        if loc is None:
            raise NotFound("Location")
        normalized_tz = _validate_tz(data.timezone) if data.timezone is not None else None
        if data.manager_membership_id is not None:
            require_membership(self.ctx, data.manager_membership_id)
        before = {"name": loc.name, "address": loc.address, "timezone": loc.timezone}
        if data.name is not None:
            loc.name = data.name
        if data.address is not None:
            loc.address = data.address
        if normalized_tz is not None:
            loc.timezone = normalized_tz
        if "manager_membership_id" in data.model_fields_set:
            loc.manager_membership_id = data.manager_membership_id
        after = {"name": loc.name, "address": loc.address, "timezone": loc.timezone}
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="location.updated",
            entity_type="location",
            entity_id=loc.id,
            changes=audit.diff(before, after),
            ip=self.ctx.ip,
        )
        return self._to_out(loc)

    def delete(self, location_id: UUID) -> None:
        loc = self.repo.get(location_id)
        if loc is None:
            raise NotFound("Location")
        item_count = self.items.count(ComplianceItem.location_id == location_id)
        if item_count > 0:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Cannot delete a location that still has compliance items.",
                status_code=409,
            )
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="location.deleted",
            entity_type="location",
            entity_id=loc.id,
            changes={"name": loc.name},
            ip=self.ctx.ip,
        )
        self.ctx.session.delete(loc)

    def _to_out(self, loc: Location) -> LocationOut:
        return LocationOut(
            id=loc.id,
            name=loc.name,
            address=loc.address,
            timezone=loc.timezone,
            manager_membership_id=loc.manager_membership_id,
            created_at=loc.created_at,
        )


# ---------- Organization & Team (US-03, US-05, US-27) ----------


class OrgService:
    def __init__(self, ctx: RequestContext, clock: Clock = system_clock) -> None:
        self.ctx = ctx
        self.clock = clock
        self.memberships = MembershipRepository(ctx.session, ctx.organization_id)
        self.mem_locations = MembershipLocationRepository(ctx.session, ctx.organization_id)
        self.invites = InvitationRepository(ctx.session, ctx.organization_id)

    def me(self) -> MeOut:
        user = self.ctx.session.get(User, self.ctx.actor.user_id)
        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if user is None or org is None:
            raise NotFound("Account")
        return MeOut(
            user_id=user.id,
            email=user.email,
            name=user.name,
            organization_id=org.id,
            organization_name=org.name,
            plan=org.plan,
            membership_id=self.ctx.membership_id,
            role=self.ctx.actor.role.value,
            location_ids=sorted(self.ctx.actor.location_ids),
            permissions=sorted(p.value for p in MATRIX[self.ctx.actor.role]),
        )

    def get_org(self) -> OrganizationOut:
        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        return self._org_out(org)

    def update_org(self, data: OrganizationUpdate) -> OrganizationOut:
        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        before = {
            "name": org.name,
            "default_timezone": org.default_timezone,
            "status_thresholds": org.status_thresholds,
        }
        if data.name is not None:
            org.name = data.name
        if data.default_timezone is not None:
            org.default_timezone = _validate_tz(data.default_timezone)
        if data.status_thresholds is not None:
            org.status_thresholds = _merge_thresholds(org.status_thresholds, data.status_thresholds)
        after = {
            "name": org.name,
            "default_timezone": org.default_timezone,
            "status_thresholds": org.status_thresholds,
        }
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="org.updated",
            entity_type="organization",
            entity_id=org.id,
            changes=audit.diff(before, after),
            ip=self.ctx.ip,
        )
        return self._org_out(org)

    def list_members(self) -> list[MemberOut]:
        rows = self.ctx.session.scalars(
            self.memberships.query().order_by(Membership.created_at.asc())
        ).all()
        loc_rows = self.ctx.session.scalars(self.mem_locations.query()).all()
        loc_map: dict[UUID, list[UUID]] = defaultdict(list)
        for lr in loc_rows:
            loc_map[lr.membership_id].append(lr.location_id)
        out: list[MemberOut] = []
        for m in rows:
            u = self.ctx.session.get(User, m.user_id)
            if u is None:
                continue
            out.append(
                MemberOut(
                    id=m.id,
                    user_id=u.id,
                    email=u.email,
                    name=u.name,
                    role=m.role,
                    status=m.status,
                    location_ids=loc_map.get(m.id, []),
                    created_at=m.created_at,
                )
            )
        return out

    def update_member(self, member_id: UUID, data: MemberUpdate) -> MemberOut:
        member = self.memberships.get(member_id)
        if member is None:
            raise NotFound("Member")
        # Same hierarchy as granting: an admin must not demote or deactivate an owner or a peer.
        if not can_grant_role(self.ctx.actor.role, Role(member.role)):
            raise PermissionDenied("You cannot change a member with this role.")
        if data.location_ids is not None:
            require_locations(self.ctx, data.location_ids)
        self._keep_an_owner(member, data)
        before = {"role": member.role, "status": member.status}

        if data.role is not None:
            try:
                target_role = Role(data.role)
            except ValueError as exc:
                raise AppError(ErrorCode.VALIDATION_ERROR, "Invalid role", status_code=422) from exc
            if not can_grant_role(self.ctx.actor.role, target_role):
                raise PermissionDenied("You cannot assign this role.")
            member.role = target_role.value

        if data.status is not None:
            if data.status not in {"active", "deactivated"}:
                raise AppError(ErrorCode.VALIDATION_ERROR, "Invalid status", status_code=422)
            if member.id == self.ctx.membership_id and data.status == "deactivated":
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    "You cannot deactivate your own account.",
                    status_code=422,
                )
            member.status = data.status
            if data.status == "deactivated":
                self.ctx.session.execute(
                    update(RefreshToken)
                    .where(
                        RefreshToken.membership_id == member.id,
                        RefreshToken.revoked_at.is_(None),
                    )
                    .values(revoked_at=self.clock.now_utc())
                )

        if data.location_ids is not None:
            self.ctx.session.execute(
                delete(MembershipLocation).where(
                    MembershipLocation.organization_id == self.ctx.organization_id,
                    MembershipLocation.membership_id == member.id,
                )
            )
            for loc_id in set(data.location_ids):
                self.mem_locations.add(membership_id=member.id, location_id=loc_id)

        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="member.updated",
            entity_type="membership",
            entity_id=member.id,
            changes=audit.diff(before, {"role": member.role, "status": member.status}),
            ip=self.ctx.ip,
        )
        u = self.ctx.session.get(User, member.user_id)
        loc_ids = list(
            self.ctx.session.scalars(
                select(MembershipLocation.location_id).where(
                    MembershipLocation.organization_id == self.ctx.organization_id,
                    MembershipLocation.membership_id == member.id,
                )
            ).all()
        )
        return MemberOut(
            id=member.id,
            user_id=member.user_id,
            email=u.email if u else "",
            name=u.name if u else "",
            role=member.role,
            status=member.status,
            location_ids=loc_ids,
            created_at=member.created_at,
        )

    def _keep_an_owner(self, member: Membership, data: MemberUpdate) -> None:
        """An organization must always have an active owner."""
        stays_owner = data.role in (None, Role.OWNER.value) and data.status in (None, "active")
        if member.role != Role.OWNER.value or member.status != "active" or stays_owner:
            return
        # Lock the owner rows so two owners cannot demote each other at the same time.
        owners = self.ctx.session.scalars(
            self.memberships.query()
            .where(Membership.role == Role.OWNER.value, Membership.status == "active")
            .order_by(Membership.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
        if not any(o.id != member.id for o in owners):
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "Make someone else an owner first. An organization needs at least one owner.",
                status_code=422,
            )

    def list_invites(self) -> list[InviteOut]:
        rows = self.ctx.session.scalars(
            self.invites.query().order_by(Invitation.created_at.desc())
        ).all()
        return [self._invite_out(r) for r in rows]

    def create_invite(self, data: InviteCreate) -> InviteOut:
        try:
            target_role = Role(data.role)
        except ValueError as exc:
            raise AppError(ErrorCode.VALIDATION_ERROR, "Invalid role", status_code=422) from exc
        if not can_grant_role(self.ctx.actor.role, target_role):
            raise PermissionDenied("You cannot invite a user with this role.")
        require_locations(self.ctx, data.location_ids)

        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        active_members = self.memberships.count(Membership.status == "active")
        pending_invites = self.invites.count(
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
        check_capacity(
            LIMITS[Plan(org.plan)].max_users,
            active_members + pending_invites,
            resource="users",
        )
        raw_token, token_hash = generate_opaque_token()
        invite = self.invites.add(
            email=str(data.email).strip().lower(),
            role=target_role.value,
            token_hash=token_hash,
            invited_by=self.ctx.actor.user_id,
            expires_at=self.clock.now_utc() + timedelta(days=7),
            location_ids=[str(lid) for lid in data.location_ids],
        )
        invite_url = f"{get_settings().FRONTEND_URL.rstrip('/')}/invites/{raw_token}"
        with contextlib.suppress(TransientEmailError):
            get_email_sender().send(
                OutgoingEmail(
                    to=invite.email,
                    subject=f"You're invited to join {org.name} on RenewTrack",
                    text=(
                        f"You have been invited to join {org.name} as {invite.role}.\n\n"
                        f"Accept your invitation (valid for 7 days):\n{invite_url}\n"
                    ),
                )
            )
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="invite.created",
            entity_type="invitation",
            entity_id=invite.id,
            changes={"email": invite.email, "role": invite.role},
            ip=self.ctx.ip,
        )
        return self._invite_out(invite)

    def revoke_invite(self, invite_id: UUID) -> None:
        invite = self.invites.get(invite_id)
        if invite is None:
            raise NotFound("Invitation")
        invite.revoked_at = self.clock.now_utc()
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="invite.revoked",
            entity_type="invitation",
            entity_id=invite.id,
            ip=self.ctx.ip,
        )

    def _org_out(self, org: Organization) -> OrganizationOut:
        return OrganizationOut(
            id=org.id,
            name=org.name,
            plan=org.plan,
            default_timezone=org.default_timezone,
            status_thresholds=org.status_thresholds or {},
            created_at=org.created_at,
        )

    def _invite_out(self, inv: Invitation) -> InviteOut:
        return InviteOut(
            id=inv.id,
            email=inv.email,
            role=inv.role,
            location_ids=inv.location_ids or [],
            expires_at=inv.expires_at,
            accepted_at=inv.accepted_at,
            revoked_at=inv.revoked_at,
            created_at=inv.created_at,
        )


# ---------- Public invite preview / accept (US-03) ----------


def preview_invite(
    session: Session, raw_token: str, clock: Clock = system_clock
) -> InvitePreviewOut:
    inv = auth_repo.find_invitation_by_hash(hash_opaque_token(raw_token))
    now = clock.now_utc()
    if inv is None or inv.revoked_at is not None or inv.accepted_at is not None:
        raise AppError(
            ErrorCode.INVITE_EXPIRED, "Invitation is invalid or expired", status_code=404
        )
    exp = inv.expires_at if inv.expires_at.tzinfo else inv.expires_at.replace(tzinfo=UTC)
    if exp <= now:
        raise AppError(ErrorCode.INVITE_EXPIRED, "Invitation has expired", status_code=410)
    org = session.get(Organization, inv.organization_id)
    return InvitePreviewOut(
        email=inv.email,
        role=inv.role,
        organization_name=org.name if org else "RenewTrack Organization",
        expires_at=inv.expires_at,
    )


def accept_invite(
    session: Session,
    raw_token: str,
    body: InviteAcceptRequest,
    *,
    ip: str | None = None,
    clock: Clock = system_clock,
) -> tuple[str, str, str]:
    """Accept an invitation: create user, membership, and return session tokens."""
    from app.services.auth import _issue_session

    db = session
    found = auth_repo.find_invitation_by_hash(hash_opaque_token(raw_token))
    now = clock.now_utc()
    if found is None or found.revoked_at is not None or found.accepted_at is not None:
        raise AppError(
            ErrorCode.INVITE_EXPIRED, "Invitation is invalid or expired", status_code=404
        )
    exp = found.expires_at if found.expires_at.tzinfo else found.expires_at.replace(tzinfo=UTC)
    if exp <= now:
        raise AppError(ErrorCode.INVITE_EXPIRED, "Invitation has expired", status_code=410)

    classes = sum(
        [
            any(c.islower() for c in body.password),
            any(c.isupper() for c in body.password),
            any(c.isdigit() for c in body.password),
            any(not c.isalnum() for c in body.password),
        ]
    )
    if classes < 3:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Use at least 3 of: lowercase, uppercase, digit, symbol",
            status_code=422,
        )

    bind_tenant(db, found.organization_id)
    inv = db.get(Invitation, found.id)
    if inv is None:
        raise AppError(ErrorCode.INVITE_EXPIRED, "Invitation not found", status_code=404)

    user = auth_repo.get_user_by_email(db, inv.email)
    if user is not None:
        raise AppError(
            ErrorCode.CONFLICT_DUPLICATE_EMAIL,
            "An account with this email already exists. Please sign in instead.",
            status_code=409,
        )

    user = auth_repo.create_user(
        db,
        email=inv.email,
        name=body.name.strip(),
        password_hash=hash_password(body.password),
        status="active",
        email_verified_at=now,
    )
    membership = auth_repo.create_membership(
        db,
        organization_id=inv.organization_id,
        user_id=user.id,
        role=inv.role,
        status="active",
    )
    for lid in inv.location_ids or []:
        db.add(
            MembershipLocation(
                organization_id=inv.organization_id,
                membership_id=membership.id,
                location_id=UUID(lid),
            )
        )
    inv.accepted_at = now
    audit.record(
        db,
        organization_id=inv.organization_id,
        actor_user_id=user.id,
        action="invite.accepted",
        entity_type="invitation",
        entity_id=inv.id,
        changes={"role": inv.role},
        ip=ip,
    )
    token_resp, raw_refresh = _issue_session(db, user=user, membership=membership, now=now)
    return token_resp.access_token, membership.role, raw_refresh


# ---------- Templates (US-10) ----------


class TemplateService:
    def __init__(self, ctx: RequestContext, clock: Clock = system_clock) -> None:
        self.ctx = ctx
        self.clock = clock
        self.items = ItemRepository(ctx.session, ctx.organization_id)
        self.cycles = CycleRepository(ctx.session, ctx.organization_id)
        self.locations = LocationRepository(ctx.session, ctx.organization_id)

    def list(self) -> list[TemplateOut]:
        templates = self.ctx.session.scalars(
            select(ItemTemplate).order_by(ItemTemplate.name.asc())
        ).all()
        return [self._to_out(t) for t in templates]

    def get(self, template_id: UUID) -> TemplateOut:
        tpl = self.ctx.session.get(ItemTemplate, template_id)
        if tpl is None:
            raise NotFound("Template")
        return self._to_out(tpl)

    def apply(self, template_id: UUID, data: TemplateApplyRequest) -> TemplateApplyResponse:
        tpl = self.ctx.session.get(ItemTemplate, template_id)
        if tpl is None:
            raise NotFound("Template")
        loc = self.locations.get(data.location_id)
        if loc is None:
            raise NotFound("Location")
        responsible = data.responsible_user_id or self.ctx.actor.user_id
        if not is_allowed(
            self.ctx.actor,
            Permission.ITEMS_WRITE,
            ResourceRef(location_id=loc.id, responsible_user_id=responsible),
        ):
            raise PermissionDenied()
        require_active_user(self.ctx, responsible)
        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")

        t_items = list(
            self.ctx.session.scalars(
                select(TemplateItem).where(TemplateItem.template_id == tpl.id)
            ).all()
        )
        if data.item_ids is not None:
            wanted = set(data.item_ids)
            t_items = [ti for ti in t_items if ti.id in wanted]

        limit = LIMITS[Plan(org.plan)].max_active_items
        current = self.items.active_count()
        if limit is not None and current + len(t_items) > limit:
            check_capacity(limit, limit, resource="items")

        expiry = data.default_expiry_date or (local_today(self.clock, loc.timezone) + timedelta(90))
        created_ids: list[UUID] = []

        for ti in t_items:
            cat = self.ctx.session.scalars(
                select(Category).where(
                    or_(
                        Category.organization_id == self.ctx.organization_id,
                        Category.organization_id.is_(None),
                    ),
                    Category.name == ti.category,
                )
            ).first()
            if cat is None:
                cat = Category(organization_id=self.ctx.organization_id, name=ti.category)
                self.ctx.session.add(cat)
                self.ctx.session.flush()

            item = self.items.add(
                location_id=loc.id,
                category_id=cat.id,
                responsible_user_id=responsible,
                title=ti.title,
                cycle_type=ti.default_cycle,
                cycle_custom_days=ti.default_custom_days,
                current_expiry_date=expiry,
                notes=ti.hint,
                tags=[tpl.industry],
            )
            cycle = self.cycles.add(
                item_id=item.id,
                issue_date=None,
                expiry_date=expiry,
                is_current=True,
            )
            item.current_cycle_id = cycle.id
            created_ids.append(item.id)

        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="template.applied",
            entity_type="item_template",
            entity_id=tpl.id,
            changes={"created_count": len(created_ids), "location_id": str(loc.id)},
            ip=self.ctx.ip,
        )
        return TemplateApplyResponse(created_count=len(created_ids), item_ids=created_ids)

    def _to_out(self, tpl: ItemTemplate) -> TemplateOut:
        rows = self.ctx.session.scalars(
            select(TemplateItem)
            .where(TemplateItem.template_id == tpl.id)
            .order_by(TemplateItem.title.asc())
        ).all()
        return TemplateOut(
            id=tpl.id,
            industry=tpl.industry,
            name=tpl.name,
            description=tpl.description,
            items=[
                TemplateItemOut(
                    id=r.id,
                    title=r.title,
                    category=r.category,
                    default_cycle=r.default_cycle,
                    default_custom_days=r.default_custom_days,
                    hint=r.hint,
                )
                for r in rows
            ],
        )


# ---------- Dashboard & Calendar (US-16, US-18) ----------


class DashboardService:
    def __init__(self, ctx: RequestContext, clock: Clock = system_clock) -> None:
        self.ctx = ctx
        self.clock = clock
        self.items = ItemRepository(ctx.session, ctx.organization_id)

    def summary(self) -> DashboardSummaryOut:
        scope = scope_for(self.ctx.actor.role, Permission.ITEMS_READ)
        if scope is None:
            raise PermissionDenied()
        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        stmt = self.items.filtered(
            location_ids=self.ctx.actor.location_ids,
            restrict_to_locations=scope is not Scope.ALL,
            include_archived=True,
        )
        rows = self.ctx.session.scalars(stmt).all()
        thresholds = (
            StatusThresholds(**org.status_thresholds)
            if org.status_thresholds
            else StatusThresholds()
        )
        counts: dict[str, int] = {
            "expired": 0,
            "expiring_7": 0,
            "expiring_30": 0,
            "expiring_90": 0,
            "healthy": 0,
            "archived": 0,
        }
        loc_cache: dict[UUID, str] = {}
        for item in rows:
            if item.location_id not in loc_cache:
                loc = self.ctx.session.get(Location, item.location_id)
                loc_cache[item.location_id] = loc.timezone if loc else org.default_timezone
            today = local_today(self.clock, loc_cache[item.location_id])
            st = compute_status(
                item.current_expiry_date,
                today,
                archived=item.archived_at is not None,
                thresholds=thresholds,
            )
            counts[st.value] = counts.get(st.value, 0) + 1
        active = sum(v for k, v in counts.items() if k != "archived")
        compliant = round(((active - counts["expired"]) / active) * 100) if active > 0 else 100
        return DashboardSummaryOut(total=len(rows), counts=counts, compliant_percent=compliant)

    def calendar(self, month: str) -> CalendarOut:
        scope = scope_for(self.ctx.actor.role, Permission.ITEMS_READ)
        if scope is None:
            raise PermissionDenied()
        try:
            year_str, mon_str = month.split("-")
            year, mon = int(year_str), int(mon_str)
            last_day = pycalendar.monthrange(year, mon)[1]
            start, end = date(year, mon, 1), date(year, mon, last_day)
        except ValueError as exc:
            raise AppError(
                ErrorCode.VALIDATION_ERROR, "month must be YYYY-MM", status_code=422
            ) from exc

        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        thresholds = (
            StatusThresholds(**org.status_thresholds)
            if org.status_thresholds
            else StatusThresholds()
        )
        rows = self.ctx.session.scalars(
            self.items.filtered(
                location_ids=self.ctx.actor.location_ids,
                restrict_to_locations=scope is not Scope.ALL,
                expiry_from=start,
                expiry_to=end,
                include_archived=False,
            )
        ).all()
        by_day: dict[date, list[dict[str, str]]] = defaultdict(list)
        today = local_today(self.clock, org.default_timezone)
        for r in rows:
            st = compute_status(
                r.current_expiry_date,
                today,
                archived=False,
                thresholds=thresholds,
            )
            by_day[r.current_expiry_date].append(
                {"id": str(r.id), "title": r.title, "status": st.value}
            )
        days = [
            CalendarDayOut(date=d, count=len(entries), items=entries)
            for d, entries in sorted(by_day.items())
        ]
        return CalendarOut(month=month, days=days)


# ---------- Notifications (US-22) ----------


class NotificationService:
    def __init__(self, ctx: RequestContext, clock: Clock = system_clock) -> None:
        self.ctx = ctx
        self.clock = clock
        self.repo = NotificationRepository(ctx.session, ctx.organization_id)

    def list(self) -> NotificationListOut:
        rows = self.ctx.session.scalars(
            self.repo.query()
            .where(Notification.user_id == self.ctx.actor.user_id)
            .order_by(Notification.created_at.desc())
            .limit(100)
        ).all()
        unread = self.repo.count(
            Notification.user_id == self.ctx.actor.user_id,
            Notification.read_at.is_(None),
        )
        return NotificationListOut(
            data=[
                NotificationOut(
                    id=n.id,
                    item_id=n.item_id,
                    message=n.message,
                    read_at=n.read_at,
                    created_at=n.created_at,
                )
                for n in rows
            ],
            unread_count=unread,
        )

    def mark_read(self, notification_id: UUID) -> NotificationOut:
        n = self.ctx.session.scalars(
            self.repo.query().where(
                Notification.id == notification_id,
                Notification.user_id == self.ctx.actor.user_id,
            )
        ).one_or_none()
        if n is None:
            raise NotFound("Notification")
        if n.read_at is None:
            n.read_at = self.clock.now_utc()
        return NotificationOut(
            id=n.id,
            item_id=n.item_id,
            message=n.message,
            read_at=n.read_at,
            created_at=n.created_at,
        )

    def mark_all_read(self) -> int:
        now = self.clock.now_utc()
        res = cast(
            CursorResult[tuple[()]],
            self.ctx.session.execute(
                update(Notification)
                .where(
                    Notification.organization_id == self.ctx.organization_id,
                    Notification.user_id == self.ctx.actor.user_id,
                    Notification.read_at.is_(None),
                )
                .values(read_at=now)
            ),
        )
        return int(res.rowcount or 0)


# ---------- Reminder settings (US-20) ----------


class SettingsService:
    def __init__(self, ctx: RequestContext) -> None:
        self.ctx = ctx
        self.repo = ReminderRuleRepository(ctx.session, ctx.organization_id)

    def get_reminder_defaults(self) -> ReminderRuleOut:
        rule = self.ctx.session.scalars(
            self.repo.query().where(ReminderRule.item_id.is_(None))
        ).one_or_none()
        if rule is None:
            return ReminderRuleOut(
                offsets_days=[90, 60, 30, 14, 7, 1],
                overdue_repeat_days=3,
                escalate_owner_after_days=7,
            )
        return ReminderRuleOut(
            offsets_days=list(rule.offsets_days),
            overdue_repeat_days=rule.overdue_repeat_days,
            escalate_owner_after_days=rule.escalate_owner_after_days,
        )

    def update_reminder_defaults(self, data: ReminderRuleUpdate) -> ReminderRuleOut:
        rule = self.ctx.session.scalars(
            self.repo.query().where(ReminderRule.item_id.is_(None))
        ).one_or_none()
        if rule is None:
            rule = self.repo.add(
                item_id=None,
                offsets_days=sorted(set(data.offsets_days or [90, 60, 30, 14, 7, 1]), reverse=True),
                overdue_repeat_days=data.overdue_repeat_days or 3,
                escalate_owner_after_days=data.escalate_owner_after_days or 7,
            )
        else:
            if data.offsets_days is not None:
                rule.offsets_days = sorted({d for d in data.offsets_days if d > 0}, reverse=True)
            if data.overdue_repeat_days is not None:
                rule.overdue_repeat_days = data.overdue_repeat_days
            if data.escalate_owner_after_days is not None:
                rule.escalate_owner_after_days = data.escalate_owner_after_days
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="settings.reminders_updated",
            entity_type="reminder_rule",
            entity_id=rule.id,
            changes={
                "offsets_days": rule.offsets_days,
                "overdue_repeat_days": rule.overdue_repeat_days,
                "escalate_owner_after_days": rule.escalate_owner_after_days,
            },
            ip=self.ctx.ip,
        )
        return ReminderRuleOut(
            offsets_days=list(rule.offsets_days),
            overdue_repeat_days=rule.overdue_repeat_days,
            escalate_owner_after_days=rule.escalate_owner_after_days,
        )


# ---------- Audit Log (US-26) ----------


class AuditService:
    def __init__(self, ctx: RequestContext) -> None:
        self.ctx = ctx
        self.repo = AuditLogRepository(ctx.session, ctx.organization_id)

    def list(self, q: AuditLogQuery) -> tuple[list[AuditLogOut], int]:
        stmt = self.repo.query()
        if q.action:
            stmt = stmt.where(AuditLog.action.ilike(f"%{q.action}%"))
        if q.entity_type:
            stmt = stmt.where(AuditLog.entity_type == q.entity_type)
        stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        rows, total = self.repo.list(stmt, page=q.page, page_size=q.page_size)
        return [
            AuditLogOut(
                id=r.id,
                actor_user_id=r.actor_user_id,
                action=r.action,
                entity_type=r.entity_type,
                entity_id=r.entity_id,
                changes=r.changes,
                ip=str(r.ip) if r.ip is not None else None,
                created_at=r.created_at,
            )
            for r in rows
        ], total
