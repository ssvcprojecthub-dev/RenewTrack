"""Audit log endpoints (US-26)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import require_permission
from app.domain.permissions import Permission
from app.schemas.common import Page, PageMeta
from app.schemas.workspace import AuditLogOut, AuditLogQuery
from app.services.audit_log import AuditService
from app.services.context import RequestContext

router = APIRouter(prefix="/audit", tags=["audit"])

CanReadAudit = Annotated[RequestContext, Depends(require_permission(Permission.AUDIT_READ))]


@router.get("", response_model=Page[AuditLogOut], summary="List audit entries (US-26)")
def list_audit(ctx: CanReadAudit, q: Annotated[AuditLogQuery, Query()]) -> Page[AuditLogOut]:
    data, total = AuditService(ctx).list(q)
    return Page(data=list(data), meta=PageMeta(page=q.page, page_size=q.page_size, total=total))
