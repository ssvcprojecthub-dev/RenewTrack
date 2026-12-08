"""Notifications endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get(
    "",
    summary="List notifications + unread count (US-22)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def get_notifications_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-22 not implemented yet")


@router.patch(
    "/{notification_id}/read",
    summary="Mark read (US-22)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def patch_notifications_1() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-22 not implemented yet")


@router.post(
    "/read-all", summary="Mark all read (US-22)", status_code=status.HTTP_501_NOT_IMPLEMENTED
)
def post_notifications_2() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-22 not implemented yet")
