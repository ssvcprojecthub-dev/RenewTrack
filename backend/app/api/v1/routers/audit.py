"""Audit endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", summary="List audit entries (US-26)", status_code=status.HTTP_501_NOT_IMPLEMENTED)
def get_audit_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-26 not implemented yet")
