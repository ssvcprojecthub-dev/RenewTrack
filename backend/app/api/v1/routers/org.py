"""Organization, membership, and invitation endpoints (US-03, US-05, US-27)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import Ctx, require_permission
from app.domain.permissions import Permission
from app.schemas.workspace import (
    InviteCreate,
    InviteOut,
    MemberItemsOut,
    MemberOut,
    MemberUpdate,
    MeOut,
    MeUpdate,
    OrganizationOut,
    OrganizationUpdate,
    ReassignOut,
    ReassignRequest,
)
from app.services.context import RequestContext
from app.services.reassignment import ReassignmentService
from app.services.workspace import OrgService

router = APIRouter(prefix="/org", tags=["organization"])

CanManageOrg = Annotated[RequestContext, Depends(require_permission(Permission.ORG_MANAGE))]
CanManageUsers = Annotated[RequestContext, Depends(require_permission(Permission.USERS_MANAGE))]


@router.get("/me", response_model=MeOut, summary="Current user profile & permissions")
def get_me(ctx: Ctx) -> MeOut:
    return OrgService(ctx).me()


@router.patch("/me", response_model=MeOut, summary="Choose which emails I get (US-21)")
def update_me(ctx: Ctx, body: MeUpdate) -> MeOut:
    return OrgService(ctx).update_me(body)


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


@router.get(
    "/members/{member_id}/items",
    response_model=list[MemberItemsOut],
    summary="Count someone's active items per location (US-05)",
)
def member_items(ctx: CanManageUsers, member_id: UUID) -> list[MemberItemsOut]:
    return ReassignmentService(ctx).items_by_location(member_id)


@router.post(
    "/members/{member_id}/reassign",
    response_model=ReassignOut,
    summary="Hand someone's active items over, per location (US-05)",
)
def reassign_items(ctx: CanManageUsers, member_id: UUID, body: ReassignRequest) -> ReassignOut:
    return ReassignmentService(ctx).reassign(member_id, body)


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


@router.post(
    "/invites/{invite_id}/resend",
    response_model=InviteOut,
    summary="Send an invite again with a new link (US-03)",
)
def resend_invite(ctx: CanManageUsers, invite_id: UUID) -> InviteOut:
    return OrgService(ctx).resend_invite(invite_id)


@router.delete(
    "/invites/{invite_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke invite (US-03)",
)
def revoke_invite(ctx: CanManageUsers, invite_id: UUID) -> None:
    OrgService(ctx).revoke_invite(invite_id)
