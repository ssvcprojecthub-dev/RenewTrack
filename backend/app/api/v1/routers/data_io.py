"""CSV import/export endpoints (US-11, US-19)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response

from app.api.deps import require_permission
from app.domain.permissions import Permission
from app.schemas.items import ItemFilterQuery
from app.schemas.workspace import ImportJobOut
from app.services.context import RequestContext
from app.services.data_io import DataIOService

router = APIRouter(prefix="/items", tags=["import-export"])

CanImportExport = Annotated[
    RequestContext, Depends(require_permission(Permission.DATA_IMPORT_EXPORT))
]


@router.get("/import/sample", summary="Download sample CSV (US-11)")
def sample_csv(ctx: CanImportExport) -> Response:
    csv_text = DataIOService(ctx).sample_csv()
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="renewtrack-sample.csv"'},
    )


@router.post("/import", response_model=ImportJobOut, summary="Upload CSV for import (US-11)")
async def import_csv(ctx: CanImportExport, file: UploadFile = File(...)) -> ImportJobOut:  # noqa: B008
    raw = await file.read()
    return DataIOService(ctx).import_csv(raw, file.filename or "import.csv")


@router.get("/export", summary="Export items to CSV, with the filters of the list (US-19)")
def export_csv(ctx: CanImportExport, q: Annotated[ItemFilterQuery, Query()]) -> Response:
    csv_text = DataIOService(ctx).export_csv(q)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="renewtrack-items.csv"'},
    )
