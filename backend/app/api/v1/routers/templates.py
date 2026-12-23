"""Industry template endpoints (US-10)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.deps import Ctx, require_permission
from app.domain.permissions import Permission
from app.schemas.workspace import TemplateApplyRequest, TemplateApplyResponse, TemplateOut
from app.services.context import RequestContext
from app.services.templates import TemplateService

router = APIRouter(prefix="/templates", tags=["templates"])

CanWrite = Annotated[RequestContext, Depends(require_permission(Permission.ITEMS_WRITE))]


@router.get("", response_model=list[TemplateOut], summary="List industry templates (US-10)")
def list_templates(ctx: Ctx) -> list[TemplateOut]:
    return TemplateService(ctx).list()


@router.get("/{template_id}", response_model=TemplateOut, summary="Template detail (US-10)")
def get_template(ctx: Ctx, template_id: UUID, location_id: UUID | None = None) -> TemplateOut:
    """With a location, says which items it already has."""
    return TemplateService(ctx).get(template_id, location_id)


@router.post(
    "/{template_id}/apply",
    response_model=TemplateApplyResponse,
    summary="Create items from template (US-10)",
)
def apply_template(
    ctx: CanWrite, template_id: UUID, body: TemplateApplyRequest
) -> TemplateApplyResponse:
    return TemplateService(ctx).apply(template_id, body)
