"""In-app notifications endpoints (US-22)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import Ctx
from app.schemas.common import PageQuery
from app.schemas.workspace import NotificationListOut, NotificationOut
from app.services.workspace import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListOut, summary="List notifications (US-22)")
def list_notifications(ctx: Ctx, q: Annotated[PageQuery, Query()]) -> NotificationListOut:
    return NotificationService(ctx).list(q)


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationOut,
    summary="Mark read (US-22)",
)
def mark_read(ctx: Ctx, notification_id: UUID) -> NotificationOut:
    return NotificationService(ctx).mark_read(notification_id)


@router.post("/read-all", summary="Mark all read (US-22)")
def mark_all_read(ctx: Ctx) -> dict[str, int]:
    return {"updated": NotificationService(ctx).mark_all_read()}
