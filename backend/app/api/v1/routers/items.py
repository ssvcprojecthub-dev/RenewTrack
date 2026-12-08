"""Compliance items (Epic 2). Routers stay thin: authorise, call one service, return."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import require_permission
from app.domain.permissions import Permission
from app.schemas.common import Page, PageMeta
from app.schemas.items import ItemCreate, ItemListQuery, ItemOut, RenewRequest
from app.services.context import RequestContext
from app.services.items import ItemService

router = APIRouter(prefix="/items", tags=["items"])

CanRead = Annotated[RequestContext, Depends(require_permission(Permission.ITEMS_READ))]
CanWrite = Annotated[RequestContext, Depends(require_permission(Permission.ITEMS_WRITE))]
CanRenew = Annotated[RequestContext, Depends(require_permission(Permission.ITEMS_RENEW))]


@router.get("", response_model=Page[ItemOut], summary="List items with filters (US-17)")
def list_items(ctx: CanRead, q: Annotated[ItemListQuery, Query()]) -> Page[ItemOut]:
    data, total = ItemService(ctx).list(q)
    return Page(data=data, meta=PageMeta(page=q.page, page_size=q.page_size, total=total))


@router.post(
    "", response_model=ItemOut, status_code=status.HTTP_201_CREATED, summary="Create item (US-06)"
)
def create_item(ctx: CanWrite, body: ItemCreate) -> ItemOut:
    return ItemService(ctx).create(body)


@router.get("/{item_id}", response_model=ItemOut, summary="Item detail")
def get_item(ctx: CanRead, item_id: UUID) -> ItemOut:
    return ItemService(ctx).get(item_id)


@router.post("/{item_id}/renew", response_model=ItemOut, summary="Mark as renewed (US-09)")
def renew_item(ctx: CanRenew, item_id: UUID, body: RenewRequest) -> ItemOut:
    return ItemService(ctx).renew(item_id, body)
