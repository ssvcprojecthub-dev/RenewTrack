"""Documents endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="", tags=["documents"])


@router.post(
    "/items/{item_id}/documents",
    summary="Start a document upload (presigned PUT) (US-13)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def post_documents_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-13 not implemented yet")


@router.post(
    "/documents/{document_id}/complete",
    summary="Validate & activate an upload (US-13)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def post_documents_1() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-13 not implemented yet")


@router.get(
    "/documents/{document_id}",
    summary="Download (302 to short-lived URL) (US-14)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def get_documents_2() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-14 not implemented yet")


@router.delete(
    "/documents/{document_id}",
    summary="Soft delete document (US-15)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def delete_documents_3() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-15 not implemented yet")
