"""Templates endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get(
    "", summary="List industry templates (US-10)", status_code=status.HTTP_501_NOT_IMPLEMENTED
)
def get_templates_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-10 not implemented yet")


@router.get(
    "/{template_id}", summary="Template detail (US-10)", status_code=status.HTTP_501_NOT_IMPLEMENTED
)
def get_templates_1() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-10 not implemented yet")


@router.post(
    "/{template_id}/apply",
    summary="Create items from template (US-10)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def post_templates_2() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-10 not implemented yet")
