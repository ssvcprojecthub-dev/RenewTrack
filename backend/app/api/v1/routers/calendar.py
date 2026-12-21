"""Calendar endpoint (US-18)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import require_permission
from app.domain.permissions import Permission
from app.schemas.workspace import CalendarOut
from app.services.context import RequestContext
from app.services.workspace import DashboardService

router = APIRouter(prefix="/calendar", tags=["calendar"])

CanRead = Annotated[RequestContext, Depends(require_permission(Permission.ITEMS_READ))]


@router.get("", response_model=CalendarOut, summary="Items by expiry date for a month (US-18)")
def get_calendar(
    ctx: CanRead,
    month: Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")],
) -> CalendarOut:
    return DashboardService(ctx).calendar(month)
