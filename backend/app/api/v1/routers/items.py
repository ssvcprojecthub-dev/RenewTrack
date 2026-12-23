"""Compliance items (Epic 2). Routers stay thin: authorise, call one service, return."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.api.deps import Ctx, require_permission
from app.domain.permissions import Permission
from app.schemas.common import Page, PageMeta
from app.schemas.items import ItemCreate, ItemListQuery, ItemOut, ItemUpdate, RenewRequest
from app.schemas.workspace import (
    CategoryCreate,
    CategoryOut,
    ItemCycleOut,
    ItemDetailOut,
    ItemReminderRuleOut,
    ReminderRuleUpdate,
)
from app.services.context import RequestContext
from app.services.items import ItemService
from app.services.reminder_rules import ReminderRuleService

router = APIRouter(prefix="/items", tags=["items"])

CanRead = Annotated[RequestContext, Depends(require_permission(Permission.ITEMS_READ))]
CanWrite = Annotated[RequestContext, Depends(require_permission(Permission.ITEMS_WRITE))]
CanRenew = Annotated[RequestContext, Depends(require_permission(Permission.ITEMS_RENEW))]


@router.get("/categories", response_model=list[CategoryOut], summary="List categories (US-12)")
def list_categories(ctx: Ctx) -> list[CategoryOut]:
    return ItemService(ctx).list_categories()


@router.post(
    "/categories",
    response_model=CategoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create custom category (US-12)",
)
def create_category(ctx: CanWrite, body: CategoryCreate) -> CategoryOut:
    return ItemService(ctx).create_category(body)


@router.get("", response_model=Page[ItemOut], summary="List items with filters (US-17)")
def list_items(ctx: CanRead, q: Annotated[ItemListQuery, Query()]) -> Page[ItemOut]:
    data, total = ItemService(ctx).list(q)
    return Page(data=data, meta=PageMeta(page=q.page, page_size=q.page_size, total=total))


@router.post(
    "", response_model=ItemOut, status_code=status.HTTP_201_CREATED, summary="Create item (US-06)"
)
def create_item(ctx: CanWrite, body: ItemCreate, request: Request, response: Response) -> ItemOut:
    item = ItemService(ctx).create(body)
    response.headers["Location"] = f"{request.url.path}/{item.id}"
    return item


@router.get("/{item_id}", response_model=ItemDetailOut, summary="Item detail")
def get_item(ctx: CanRead, item_id: UUID) -> ItemDetailOut:
    return ItemService(ctx).get(item_id)


@router.patch("/{item_id}", response_model=ItemDetailOut, summary="Update item (US-07)")
def update_item(ctx: CanWrite, item_id: UUID, body: ItemUpdate) -> ItemDetailOut:
    return ItemService(ctx).update(item_id, body)


@router.post("/{item_id}/renew", response_model=ItemOut, summary="Mark as renewed (US-09)")
def renew_item(ctx: CanRenew, item_id: UUID, body: RenewRequest) -> ItemOut:
    return ItemService(ctx).renew(item_id, body)


@router.post(
    "/{item_id}/acknowledge",
    response_model=ItemDetailOut,
    summary="Say that the overdue renewal is being worked on (US-23)",
)
def acknowledge_item(ctx: CanRenew, item_id: UUID) -> ItemDetailOut:
    return ItemService(ctx).acknowledge(item_id)


@router.post("/{item_id}/archive", response_model=ItemDetailOut, summary="Archive item (US-07)")
def archive_item(ctx: CanWrite, item_id: UUID) -> ItemDetailOut:
    return ItemService(ctx).archive(item_id)


@router.post("/{item_id}/unarchive", response_model=ItemDetailOut, summary="Unarchive item (US-07)")
def unarchive_item(ctx: CanWrite, item_id: UUID) -> ItemDetailOut:
    return ItemService(ctx).unarchive(item_id)


@router.get(
    "/{item_id}/history", response_model=list[ItemCycleOut], summary="Cycle history (US-09)"
)
def item_history(ctx: CanRead, item_id: UUID) -> list[ItemCycleOut]:
    return ItemService(ctx).history(item_id)


@router.get(
    "/{item_id}/reminder-rule",
    response_model=ItemReminderRuleOut,
    summary="When reminders for this item are sent (US-20)",
)
def get_reminder_rule(ctx: CanRead, item_id: UUID) -> ItemReminderRuleOut:
    return ReminderRuleService(ctx).get_for_item(item_id)


@router.patch(
    "/{item_id}/reminder-rule",
    response_model=ItemReminderRuleOut,
    summary="Give this item its own reminder schedule (US-20)",
)
def update_reminder_rule(
    ctx: CanWrite, item_id: UUID, body: ReminderRuleUpdate
) -> ItemReminderRuleOut:
    return ReminderRuleService(ctx).update_for_item(item_id, body)


@router.delete(
    "/{item_id}/reminder-rule",
    response_model=ItemReminderRuleOut,
    summary="Use the organization's reminder schedule again (US-20)",
)
def reset_reminder_rule(ctx: CanWrite, item_id: UUID) -> ItemReminderRuleOut:
    return ReminderRuleService(ctx).reset_item(item_id)
