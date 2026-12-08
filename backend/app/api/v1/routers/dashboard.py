"""Dashboard endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get(
    "/summary",
    summary="Status counts per location (US-16)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def get_dashboard_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-16 not implemented yet")
