"""Invitation email, and accepting an invitation without being signed in (US-03)."""

from __future__ import annotations

from datetime import datetime
from html import escape
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.clock import Clock, system_clock
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.security import hash_opaque_token, hash_password
from app.db.session import bind_tenant
from app.domain.invitations import InviteState, invite_state
from app.domain.plans import LIMITS, Plan, check_capacity
from app.integrations.email import (
    OutgoingEmail,
    PermanentEmailError,
    TransientEmailError,
    get_email_sender,
)
from app.models import Invitation, Location, Membership, Organization
from app.repositories import auth as auth_repo
from app.repositories.locations import LocationRepository
from app.repositories.workspace import (
    InvitationRepository,
    MembershipLocationRepository,
    MembershipRepository,
)
from app.schemas.auth import InviteAcceptRequest, InvitePreviewOut
from app.services import audit
from app.services.auth import AuthOutcome, issue_session

_CANNOT_ACCEPT = {
    InviteState.ACCEPTED: "This invitation has already been used. Sign in instead.",
    InviteState.REVOKED: "This invitation is no longer valid. Ask for a new one.",
    InviteState.EXPIRED: "This invitation has expired. Ask for a new one.",
}


def build_invite_email(
    *,
    to: str,
    organization_name: str,
    inviter_name: str,
    role: str,
    raw_token: str,
) -> OutgoingEmail:
    settings = get_settings()
    # Names are typed by users: collapse whitespace so none can add lines or mail headers.
    organization = " ".join(organization_name.split())
    inviter = " ".join(inviter_name.split())
    url = f"{settings.FRONTEND_URL.rstrip('/')}/accept-invite?token={raw_token}"
    intro = f"{inviter} has invited you to join {organization} on RenewTrack as {role}."
    about = "RenewTrack tracks licences, permits and contracts so nothing expires unnoticed."
    expiry = f"This link works once and expires in {settings.INVITE_TTL_DAYS} days."
    ignore = "If you were not expecting this, you can safely ignore this email."
    return OutgoingEmail(
        to=to,
        subject=f"Join {organization} on RenewTrack",
        text=f"Hello,\n\n{intro}\n{about}\n\nAccept the invitation:\n{url}\n\n{expiry}\n{ignore}\n",
        html=(
            '<div style="font-family:Arial,sans-serif;font-size:16px;color:#0f172a">'
            f"<p>Hello,</p><p>{escape(intro)}<br>{escape(about)}</p>"
            f'<p><a href="{escape(url)}" style="display:inline-block;padding:12px 20px;'
            "background:#2563eb;color:#ffffff;border-radius:8px;text-decoration:none;"
            'font-weight:bold">Accept invitation</a></p>'
            f'<p style="font-size:14px;color:#475569">{escape(expiry)}<br>{escape(ignore)}</p>'
            "</div>"
        ),
    )


def send_invite_email(msg: OutgoingEmail) -> None:
    """Raises if the email cannot be sent, so the caller's transaction saves nothing."""
    try:
        get_email_sender().send(msg)
    except PermanentEmailError as exc:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "The email server rejected this address. Check it and try again.",
            status_code=422,
        ) from exc
    except TransientEmailError as exc:
        raise AppError(
            ErrorCode.INTERNAL_ERROR,
            "The invitation email could not be sent. Try again in a few minutes.",
            status_code=503,
        ) from exc


def _load_pending(
    session: Session, raw_token: str, now: datetime
) -> tuple[Invitation, Organization]:
    """Find the invitation, bind its tenant, and lock it so it can be used only once."""
    organization_id = auth_repo.find_invite_organization(hash_opaque_token(raw_token))
    invalid = AppError(
        ErrorCode.INVITE_EXPIRED, _CANNOT_ACCEPT[InviteState.REVOKED], status_code=410
    )
    if organization_id is None:
        raise invalid
    bind_tenant(session, organization_id)
    repo = InvitationRepository(session, organization_id)
    invite = session.scalars(
        repo.query().where(Invitation.token_hash == hash_opaque_token(raw_token)).with_for_update()
    ).one_or_none()
    org = session.get(Organization, organization_id)
    if invite is None or org is None:
        raise invalid
    state = invite_state(
        accepted_at=invite.accepted_at,
        revoked_at=invite.revoked_at,
        expires_at=invite.expires_at,
        now=now,
    )
    if state is not InviteState.PENDING:
        raise AppError(ErrorCode.INVITE_EXPIRED, _CANNOT_ACCEPT[state], status_code=410)
    return invite, org


def preview(session: Session, raw_token: str, *, clock: Clock = system_clock) -> InvitePreviewOut:
    invite, org = _load_pending(session, raw_token, clock.now_utc())
    return InvitePreviewOut(organization_name=org.name, email=invite.email, role=invite.role)


def accept(
    session: Session,
    body: InviteAcceptRequest,
    *,
    ip: str | None = None,
    clock: Clock = system_clock,
) -> AuthOutcome:
    now = clock.now_utc()
    invite, org = _load_pending(session, body.token, now)
    if body.password.lower() == invite.email:
        raise AppError(
            ErrorCode.VALIDATION_ERROR, "Password cannot match your email address", status_code=422
        )
    # A person belongs to one organization until US-30: sign-in picks a single membership.
    if auth_repo.get_user_by_email(session, invite.email) is not None:
        raise AppError(
            ErrorCode.CONFLICT_DUPLICATE_EMAIL,
            "This email already has a RenewTrack account. Ask to be invited at another address.",
            status_code=409,
        )
    memberships = MembershipRepository(session, org.id)
    check_capacity(
        LIMITS[Plan(org.plan)].max_users,
        memberships.count(Membership.status == "active"),
        resource="users",
    )

    user = auth_repo.create_user(
        session,
        email=invite.email,
        name=body.name,
        password_hash=hash_password(body.password),
        status="active",
        email_verified_at=now,  # the link was sent to this address
    )
    membership = auth_repo.create_membership(
        session, organization_id=org.id, user_id=user.id, role=invite.role
    )
    # Skip locations deleted since the invitation was sent.
    wanted = [UUID(lid) for lid in invite.location_ids or []]
    locations = LocationRepository(session, org.id)
    links = MembershipLocationRepository(session, org.id)
    for location in session.scalars(locations.query().where(Location.id.in_(wanted))).all():
        links.add(membership_id=membership.id, location_id=location.id)
    invite.accepted_at = now
    audit.record(
        session,
        organization_id=org.id,
        actor_user_id=user.id,
        action="invite.accepted",
        entity_type="invitation",
        entity_id=invite.id,
        changes={"email": invite.email, "role": invite.role},
        ip=ip,
    )
    token_response, raw_refresh = issue_session(session, user=user, membership=membership, now=now)
    return AuthOutcome(token_response=token_response, refresh_token=raw_refresh)
