"""Settings endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get(
    "/reminders",
    summary="Get reminder defaults (US-20)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def get_settings_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-20 not implemented yet")


@router.patch(
    "/reminders",
    summary="Update reminder defaults (US-20)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def patch_settings_1() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-20 not implemented yet")
