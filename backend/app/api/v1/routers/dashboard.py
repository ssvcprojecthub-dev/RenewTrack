"""Dashboard endpoints (US-16). Routers stay thin: authorise, call one service, return."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import require_permission
from app.domain.permissions import Permission
from app.schemas.dashboard import (
    DashboardSummaryOut,
    StatusThresholdsOut,
    StatusThresholdsUpdate,
)
from app.services.context import RequestContext
from app.services.dashboard import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

CanRead = Annotated[RequestContext, Depends(require_permission(Permission.ITEMS_READ))]
CanManageOrg = Annotated[RequestContext, Depends(require_permission(Permission.ORG_MANAGE))]


@router.get(
    "/summary",
    response_model=DashboardSummaryOut,
    summary="Status counts per location (US-16)",
)
def get_dashboard_summary(
    ctx: CanRead,
    location_id: Annotated[UUID | None, Query()] = None,
    mine: Annotated[bool, Query(description="Only items the caller is responsible for")] = False,
) -> DashboardSummaryOut:
    return DashboardService(ctx).summary(location_id=location_id, mine=mine)


@router.patch(
    "/thresholds",
    response_model=StatusThresholdsOut,
    summary="Update organization status thresholds (US-16)",
)
def update_status_thresholds(
    ctx: CanManageOrg,
    body: StatusThresholdsUpdate,
) -> StatusThresholdsOut:
    return DashboardService(ctx).update_thresholds(body)
