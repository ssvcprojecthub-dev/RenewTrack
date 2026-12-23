"""FastAPI dependencies: DB session, authentication, tenant binding, permissions."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, ErrorCode, PermissionDenied
from app.core.security import decode_access_token
from app.db.session import SessionLocal, bind_tenant
from app.domain.permissions import Actor, Permission, Role, scope_for
from app.models import Membership, MembershipLocation, User
from app.services.context import RequestContext

bearer = HTTPBearer(auto_error=False)


def get_db() -> Iterator[Session]:
    """One transaction per request; committed on success, rolled back on error."""
    with SessionLocal() as session, session.begin():
        yield session


# "function" scope commits before the response is sent, so a client never gets a success that was
# not saved, and its next request always sees the change.
DbSession = Annotated[Session, Depends(get_db, scope="function")]


def get_context(
    request: Request,
    session: DbSession,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> RequestContext:
    if creds is None:
        raise AppError(ErrorCode.AUTH_REQUIRED, "Authentication required", status_code=401)
    try:
        claims = decode_access_token(creds.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise AppError(ErrorCode.AUTH_TOKEN_EXPIRED, "Token expired", status_code=401) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(ErrorCode.AUTH_REQUIRED, "Invalid token", status_code=401) from exc

    org_id, user_id, membership_id = UUID(claims["org"]), UUID(claims["sub"]), UUID(claims["mid"])

    # Bind RLS *before* touching any tenant table.
    bind_tenant(session, org_id)

    # Re-check status every request so deactivation is immediate (US-05).
    membership = session.scalars(
        select(Membership).where(
            Membership.id == membership_id,
            Membership.organization_id == org_id,
            Membership.user_id == user_id,
        )
    ).one_or_none()
    user = session.get(User, user_id)
    if (
        membership is None
        or membership.status != "active"
        or user is None
        or user.status != "active"
    ):
        raise AppError(ErrorCode.AUTH_REQUIRED, "Account is not active", status_code=401)

    location_ids = frozenset(
        session.scalars(
            select(MembershipLocation.location_id).where(
                MembershipLocation.membership_id == membership.id
            )
        ).all()
    )
    return RequestContext(
        session=session,
        organization_id=org_id,
        membership_id=membership.id,
        actor=Actor(user_id=user_id, role=Role(membership.role), location_ids=location_ids),
        ip=request.client.host if request.client else None,
    )


Ctx = Annotated[RequestContext, Depends(get_context)]


def require_permission(permission: Permission) -> Callable[[RequestContext], RequestContext]:
    """Coarse gate: does the role have this permission at all? Services do the scoped check."""

    def _dep(ctx: Ctx) -> RequestContext:
        if scope_for(ctx.actor.role, permission) is None:
            raise PermissionDenied()
        return ctx

    return _dep
