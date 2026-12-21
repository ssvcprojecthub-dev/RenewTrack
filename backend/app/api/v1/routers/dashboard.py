"""Dashboard summary endpoint (US-16)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import require_permission
from app.domain.permissions import Permission
from app.schemas.workspace import DashboardSummaryOut
from app.services.context import RequestContext
from app.services.workspace import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

CanRead = Annotated[RequestContext, Depends(require_permission(Permission.ITEMS_READ))]


@router.get("/summary", response_model=DashboardSummaryOut, summary="Status counts (US-16)")
def dashboard_summary(ctx: CanRead) -> DashboardSummaryOut:
    return DashboardService(ctx).summary()
