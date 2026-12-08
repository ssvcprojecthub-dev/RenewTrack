"""Organization endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/org", tags=["organization"])


@router.get("", summary="Get organization (US-27)", status_code=status.HTTP_501_NOT_IMPLEMENTED)
def get_organization_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-27 not implemented yet")


@router.patch(
    "", summary="Update organization settings (US-27)", status_code=status.HTTP_501_NOT_IMPLEMENTED
)
def patch_organization_1() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-27 not implemented yet")


@router.get("/members", summary="List members (US-03)", status_code=status.HTTP_501_NOT_IMPLEMENTED)
def get_organization_2() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-03 not implemented yet")


@router.patch(
    "/members/{member_id}",
    summary="Change role / deactivate (US-05)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def patch_organization_3() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-05 not implemented yet")


@router.post(
    "/invites", summary="Invite a team member (US-03)", status_code=status.HTTP_501_NOT_IMPLEMENTED
)
def post_organization_4() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-03 not implemented yet")


@router.delete(
    "/invites/{invite_id}",
    summary="Revoke invite (US-03)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def delete_organization_5() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-03 not implemented yet")
