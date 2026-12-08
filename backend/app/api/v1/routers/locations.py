"""Locations endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/locations", tags=["locations"])


@router.get("", summary="List locations (US-04)", status_code=status.HTTP_501_NOT_IMPLEMENTED)
def get_locations_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-04 not implemented yet")


@router.post("", summary="Create location (US-04)", status_code=status.HTTP_501_NOT_IMPLEMENTED)
def post_locations_1() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-04 not implemented yet")


@router.patch(
    "/{location_id}", summary="Update location (US-04)", status_code=status.HTTP_501_NOT_IMPLEMENTED
)
def patch_locations_2() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-04 not implemented yet")


@router.delete(
    "/{location_id}", summary="Delete location (US-04)", status_code=status.HTTP_501_NOT_IMPLEMENTED
)
def delete_locations_3() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-04 not implemented yet")
