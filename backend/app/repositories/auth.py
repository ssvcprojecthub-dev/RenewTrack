"""Data access for authentication (global identity tables + narrow RLS lookup helpers)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.session import SystemSessionLocal
from app.models import Invitation, Membership, Organization, RefreshToken, User


def get_user_by_email(session: Session, email: str) -> User | None:
    return session.scalars(select(User).where(User.email == email)).one_or_none()


def get_user_by_id(session: Session, user_id: UUID) -> User | None:
    return session.get(User, user_id)


def create_organization(session: Session, *, name: str, default_timezone: str) -> Organization:
    org = Organization(name=name, default_timezone=default_timezone)
    session.add(org)
    session.flush()
    return org


def create_user(
    session: Session,
    *,
    email: str,
    name: str,
    password_hash: str,
    status: str,
    email_verified_at: datetime | None,
) -> User:
    user = User(
        email=email,
        name=name,
        password_hash=password_hash,
        status=status,
        email_verified_at=email_verified_at,
    )
    session.add(user)
    session.flush()
    return user


def create_membership(
    session: Session,
    *,
    organization_id: UUID,
    user_id: UUID,
    role: str,
    status: str = "active",
) -> Membership:
    """Caller must bind RLS tenant (`bind_tenant(session, organization_id)`) first."""
    membership = Membership(
        organization_id=organization_id,
        user_id=user_id,
        role=role,
        status=status,
    )
    session.add(membership)
    session.flush()
    return membership


def find_active_membership_for_user(user_id: UUID) -> Membership | None:
    """Lookup the user's primary active membership during login (before org_id is known).

    ``memberships`` has FORCE ROW LEVEL SECURITY, so this narrow read-only query uses the
    system role strictly to locate the single tenant needed to bind RLS for the request.
    """
    with SystemSessionLocal() as sys_session:
        return sys_session.scalars(
            select(Membership)
            .where(Membership.user_id == user_id, Membership.status == "active")
            .order_by(Membership.created_at.asc())
            .limit(1)
        ).one_or_none()


def find_invite_organization(token_hash: str) -> UUID | None:
    """Which tenant an invitation belongs to, before anyone is signed in.

    Like ``find_active_membership_for_user``: a narrow read-only lookup with the system role, only
    to learn which tenant to bind. The invitation itself is then read under RLS.
    """
    with SystemSessionLocal() as sys_session:
        return sys_session.scalars(
            select(Invitation.organization_id).where(Invitation.token_hash == token_hash)
        ).one_or_none()


def get_membership_by_id(membership_id: UUID) -> Membership | None:
    """Lookup a single membership by ID during refresh-token rotation."""
    with SystemSessionLocal() as sys_session:
        return sys_session.get(Membership, membership_id)


def create_refresh_token(
    session: Session,
    *,
    user_id: UUID,
    membership_id: UUID,
    family_id: UUID,
    token_hash: str,
    expires_at: datetime,
) -> RefreshToken:
    row = RefreshToken(
        user_id=user_id,
        membership_id=membership_id,
        family_id=family_id,
        token_hash=token_hash,
        expires_at=expires_at,
    )
    session.add(row)
    session.flush()
    return row


def get_refresh_token_by_hash(session: Session, token_hash: str) -> RefreshToken | None:
    """Locks the row, so a token presented twice at once cannot start two sessions."""
    return session.scalars(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    ).one_or_none()


def revoke_refresh_family(session: Session, *, family_id: UUID, revoked_at: datetime) -> None:
    session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=revoked_at)
    )


def revoke_all_user_refresh_tokens(
    session: Session, *, user_id: UUID, revoked_at: datetime
) -> None:
    session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=revoked_at)
    )
