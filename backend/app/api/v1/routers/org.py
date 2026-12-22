"""Organization, membership, and invitation endpoints (US-03, US-05, US-27)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.deps import Ctx, DbSession, require_permission
from app.api.v1.routers.auth import _set_refresh_cookie
from app.core.config import get_settings
from app.domain.permissions import Permission
from app.schemas.auth import TokenResponse
from app.schemas.workspace import (
    InviteAcceptRequest,
    InviteCreate,
    InviteOut,
    InvitePreviewOut,
    MemberOut,
    MemberUpdate,
    MeOut,
    OrganizationOut,
    OrganizationUpdate,
)
from app.services.context import RequestContext
from app.services.workspace import OrgService, accept_invite, preview_invite

router = APIRouter(prefix="/org", tags=["organization"])

CanManageOrg = Annotated[RequestContext, Depends(require_permission(Permission.ORG_MANAGE))]
CanManageUsers = Annotated[RequestContext, Depends(require_permission(Permission.USERS_MANAGE))]


@router.get("/me", response_model=MeOut, summary="Current user profile & permissions")
def get_me(ctx: Ctx) -> MeOut:
    return OrgService(ctx).me()


@router.get("", response_model=OrganizationOut, summary="Get organization (US-27)")
def get_org(ctx: Ctx) -> OrganizationOut:
    return OrgService(ctx).get_org()


@router.patch("", response_model=OrganizationOut, summary="Update organization settings (US-27)")
def update_org(ctx: CanManageOrg, body: OrganizationUpdate) -> OrganizationOut:
    return OrgService(ctx).update_org(body)


@router.get("/members", response_model=list[MemberOut], summary="List members (US-03)")
def list_members(ctx: Ctx) -> list[MemberOut]:
    return OrgService(ctx).list_members()


@router.patch(
    "/members/{member_id}",
    response_model=MemberOut,
    summary="Change role / deactivate (US-05)",
)
def update_member(ctx: CanManageUsers, member_id: UUID, body: MemberUpdate) -> MemberOut:
    return OrgService(ctx).update_member(member_id, body)


@router.get("/invites", response_model=list[InviteOut], summary="List invites (US-03)")
def list_invites(ctx: CanManageUsers) -> list[InviteOut]:
    return OrgService(ctx).list_invites()


@router.post(
    "/invites",
    response_model=InviteOut,
    status_code=status.HTTP_201_CREATED,
    summary="Invite a team member (US-03)",
)
def create_invite(ctx: CanManageUsers, body: InviteCreate) -> InviteOut:
    return OrgService(ctx).create_invite(body)


@router.delete(
    "/invites/{invite_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke invite (US-03)",
)
def revoke_invite(ctx: CanManageUsers, invite_id: UUID) -> None:
    OrgService(ctx).revoke_invite(invite_id)


invites_router = APIRouter(prefix="/invites", tags=["organization"])


@invites_router.get("/{token}", response_model=InvitePreviewOut, summary="Preview invite (US-03)")
def get_invite_preview(token: str, session: DbSession) -> InvitePreviewOut:
    return preview_invite(session, token)


@invites_router.post(
    "/{token}/accept",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Accept invite and create account (US-03)",
)
def accept_invite_endpoint(
    token: str,
    body: InviteAcceptRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> TokenResponse:
    access_token, role, raw_refresh = accept_invite(
        session,
        token,
        body,
        ip=request.client.host if request.client else None,
    )
    _set_refresh_cookie(response, raw_refresh)
    return TokenResponse(
        access_token=access_token,
        expires_in=get_settings().ACCESS_TOKEN_TTL_MINUTES * 60,
        role=role,
    )
