"""Calendar endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get(
    "",
    summary="Items by expiry date for a month (US-18)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def get_calendar_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-18 not implemented yet")
