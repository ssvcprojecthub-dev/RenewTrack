"""Import-Export endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/items", tags=["import-export"])


@router.get(
    "/import/sample",
    summary="Download sample CSV (US-11)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def get_import_export_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-11 not implemented yet")


@router.post(
    "/import",
    summary="Upload CSV for import (max 500 rows) (US-11)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def post_import_export_1() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-11 not implemented yet")


@router.get(
    "/export",
    summary="Export filtered items to CSV (US-19)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def get_import_export_2() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-19 not implemented yet")
