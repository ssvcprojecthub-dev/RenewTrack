"""Reminder settings endpoints (US-20)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Ctx, require_permission
from app.domain.permissions import Permission
from app.schemas.workspace import ReminderRuleOut, ReminderRuleUpdate
from app.services.context import RequestContext
from app.services.reminder_rules import ReminderRuleService

router = APIRouter(prefix="/settings", tags=["settings"])

CanManageOrg = Annotated[RequestContext, Depends(require_permission(Permission.ORG_MANAGE))]


@router.get(
    "/reminders",
    response_model=ReminderRuleOut,
    summary="Get reminder defaults (US-20)",
)
def get_reminder_defaults(ctx: Ctx) -> ReminderRuleOut:
    return ReminderRuleService(ctx).get_default()


@router.patch(
    "/reminders",
    response_model=ReminderRuleOut,
    summary="Update reminder defaults (US-20)",
)
def update_reminder_defaults(ctx: CanManageOrg, body: ReminderRuleUpdate) -> ReminderRuleOut:
    return ReminderRuleService(ctx).update_default(body)
