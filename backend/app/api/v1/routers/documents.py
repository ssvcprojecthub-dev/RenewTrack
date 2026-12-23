"""Document vault endpoints (US-13, US-14, US-15)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import RedirectResponse

from app.api.deps import require_permission
from app.domain.permissions import Permission
from app.schemas.workspace import (
    DocumentInitRequest,
    DocumentInitResponse,
    DocumentLinkOut,
    DocumentOut,
)
from app.services.context import RequestContext
from app.services.documents import DocumentService

router = APIRouter(prefix="", tags=["documents"])

CanRead = Annotated[RequestContext, Depends(require_permission(Permission.DOCUMENTS_READ))]
CanWrite = Annotated[RequestContext, Depends(require_permission(Permission.DOCUMENTS_WRITE))]
CanDelete = Annotated[RequestContext, Depends(require_permission(Permission.DOCUMENTS_DELETE))]


@router.get(
    "/items/{item_id}/documents",
    response_model=list[DocumentOut],
    summary="List documents for an item (US-14)",
)
def list_documents(ctx: CanRead, item_id: UUID) -> list[DocumentOut]:
    return DocumentService(ctx).list_for_item(item_id)


@router.post(
    "/items/{item_id}/documents",
    response_model=DocumentInitResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a document upload (presigned PUT) (US-13)",
)
def init_document_upload(
    ctx: CanWrite, item_id: UUID, body: DocumentInitRequest
) -> DocumentInitResponse:
    return DocumentService(ctx).init_upload(item_id, body)


@router.post(
    "/documents/{document_id}/complete",
    response_model=DocumentOut,
    summary="Validate & activate an upload (US-13)",
)
def complete_document_upload(ctx: CanWrite, document_id: UUID) -> DocumentOut:
    return DocumentService(ctx).complete_upload(document_id)


@router.get(
    "/documents/{document_id}",
    summary="Download (302 to short-lived URL) (US-14)",
)
def download_document(ctx: CanRead, document_id: UUID) -> RedirectResponse:
    link = DocumentService(ctx).link(document_id)
    return RedirectResponse(url=link.url, status_code=status.HTTP_302_FOUND)


@router.get(
    "/documents/{document_id}/link",
    response_model=DocumentLinkOut,
    summary="Short-lived link to download or view a document (US-14)",
)
def document_link(ctx: CanRead, document_id: UUID, inline: bool = False) -> DocumentLinkOut:
    return DocumentService(ctx).link(document_id, inline=inline)


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft delete document (US-15)",
)
def delete_document(ctx: CanDelete, document_id: UUID) -> None:
    DocumentService(ctx).soft_delete(document_id)
