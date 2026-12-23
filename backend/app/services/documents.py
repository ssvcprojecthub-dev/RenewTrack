"""Document vault service (US-13, US-14, US-15) — private object storage (ADR-0007)."""

from __future__ import annotations

from uuid import UUID

from app.core.clock import Clock, system_clock
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode, NotFound, PermissionDenied
from app.domain.permissions import Permission, ResourceRef, is_allowed
from app.integrations.storage import (
    ALLOWED_CONTENT_TYPES,
    build_storage_key,
    get_storage,
    sniff_content_type,
)
from app.models import ComplianceItem, Document
from app.repositories.items import ItemRepository
from app.repositories.workspace import DocumentRepository
from app.schemas.workspace import DocumentInitRequest, DocumentInitResponse, DocumentOut
from app.services import audit
from app.services.context import RequestContext


class DocumentService:
    def __init__(self, ctx: RequestContext, clock: Clock = system_clock) -> None:
        self.ctx = ctx
        self.clock = clock
        self.items = ItemRepository(ctx.session, ctx.organization_id)
        self.docs = DocumentRepository(ctx.session, ctx.organization_id)

    def list_for_item(self, item_id: UUID) -> list[DocumentOut]:
        item = self._load_item(item_id, Permission.DOCUMENTS_READ)
        rows = self.ctx.session.scalars(
            self.docs.query()
            .where(
                Document.item_id == item.id,
                Document.status == "active",
                Document.deleted_at.is_(None),
            )
            .order_by(Document.created_at.desc())
        ).all()
        return [self._to_out(d) for d in rows]

    def init_upload(self, item_id: UUID, data: DocumentInitRequest) -> DocumentInitResponse:
        item = self._load_item(item_id, Permission.DOCUMENTS_WRITE)
        settings = get_settings()
        if data.content_type not in ALLOWED_CONTENT_TYPES:
            raise AppError(
                ErrorCode.DOCUMENT_TYPE_NOT_ALLOWED,
                "Only PDF, PNG, and JPEG files are allowed.",
                status_code=415,
            )
        if data.size_bytes > settings.MAX_UPLOAD_BYTES:
            raise AppError(
                ErrorCode.DOCUMENT_TOO_LARGE,
                "File exceeds the 10 MB limit.",
                status_code=413,
            )
        key = build_storage_key(self.ctx.organization_id, item.id)
        doc = self.docs.add(
            item_id=item.id,
            cycle_id=item.current_cycle_id,
            storage_key=key,
            original_name=data.filename,
            content_type=data.content_type,
            size_bytes=data.size_bytes,
            status="pending",
            uploaded_by=self.ctx.actor.user_id,
        )
        storage = get_storage()
        url = storage.presigned_put(key, data.content_type, data.size_bytes)
        return DocumentInitResponse(document_id=doc.id, upload_url=url, storage_key=key)

    def complete_upload(self, document_id: UUID) -> DocumentOut:
        doc = self.docs.get(document_id)
        if doc is None or doc.deleted_at is not None:
            raise NotFound("Document")
        self._load_item(doc.item_id, Permission.DOCUMENTS_WRITE)

        storage = get_storage()
        head = storage.read_head(doc.storage_key, 16)
        detected = sniff_content_type(head)
        if detected is None:
            storage.delete(doc.storage_key)
            raise AppError(
                ErrorCode.DOCUMENT_TYPE_NOT_ALLOWED,
                "Uploaded file content does not match PDF, PNG, or JPEG.",
                status_code=415,
            )
        actual_size = storage.size(doc.storage_key)
        if actual_size > get_settings().MAX_UPLOAD_BYTES:
            storage.delete(doc.storage_key)
            raise AppError(
                ErrorCode.DOCUMENT_TOO_LARGE,
                "File exceeds the 10 MB limit.",
                status_code=413,
            )
        doc.content_type = detected
        doc.size_bytes = actual_size
        doc.status = "active"
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="document.uploaded",
            entity_type="document",
            entity_id=doc.id,
            changes={"name": doc.original_name, "size_bytes": actual_size},
            ip=self.ctx.ip,
        )
        return self._to_out(doc)

    def download_url(self, document_id: UUID) -> str:
        doc = self.docs.get(document_id)
        if doc is None or doc.deleted_at is not None or doc.status != "active":
            raise NotFound("Document")
        self._load_item(doc.item_id, Permission.DOCUMENTS_READ)
        safe_name = doc.original_name.replace('"', "").replace("\r", "").replace("\n", "")
        return get_storage().presigned_get(doc.storage_key, safe_name)

    def upload_direct(self, item_id: UUID, filename: str, data: bytes) -> DocumentOut:
        item = self._load_item(item_id, Permission.DOCUMENTS_WRITE)
        settings = get_settings()
        if len(data) > settings.MAX_UPLOAD_BYTES:
            raise AppError(
                ErrorCode.DOCUMENT_TOO_LARGE,
                "File exceeds the 10 MB limit.",
                status_code=413,
            )
        detected = sniff_content_type(data[:16])
        if detected is None:
            raise AppError(
                ErrorCode.DOCUMENT_TYPE_NOT_ALLOWED,
                "Only PDF, PNG, and JPEG files are allowed.",
                status_code=415,
            )
        key = build_storage_key(self.ctx.organization_id, item.id)
        get_storage().put_bytes(key, data, detected)
        doc = self.docs.add(
            item_id=item.id,
            cycle_id=item.current_cycle_id,
            storage_key=key,
            original_name=filename[:255] or "document",
            content_type=detected,
            size_bytes=len(data),
            status="active",
            uploaded_by=self.ctx.actor.user_id,
        )
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="document.uploaded",
            entity_type="document",
            entity_id=doc.id,
            changes={"name": doc.original_name, "size_bytes": len(data)},
            ip=self.ctx.ip,
        )
        return self._to_out(doc)

    def read_document(self, document_id: UUID) -> tuple[bytes, str, str]:
        doc = self.docs.get(document_id)
        if doc is None or doc.deleted_at is not None or doc.status != "active":
            raise NotFound("Document")
        self._load_item(doc.item_id, Permission.DOCUMENTS_READ)
        safe_name = doc.original_name.replace('"', "").replace("\r", "").replace("\n", "")
        return get_storage().read_bytes(doc.storage_key), doc.content_type, safe_name

    def soft_delete(self, document_id: UUID) -> None:
        doc = self.docs.get(document_id)
        if doc is None or doc.deleted_at is not None:
            raise NotFound("Document")
        self._load_item(doc.item_id, Permission.DOCUMENTS_DELETE)
        doc.deleted_at = self.clock.now_utc()
        doc.deleted_by = self.ctx.actor.user_id
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="document.deleted",
            entity_type="document",
            entity_id=doc.id,
            changes={"name": doc.original_name},
            ip=self.ctx.ip,
        )

    def _load_item(self, item_id: UUID, perm: Permission) -> ComplianceItem:
        item = self.items.get(item_id)
        if item is None:
            raise NotFound("Item")
        ref = ResourceRef(
            location_id=item.location_id, responsible_user_id=item.responsible_user_id
        )
        if not is_allowed(self.ctx.actor, Permission.ITEMS_READ, ref):
            raise NotFound("Item")
        if not is_allowed(self.ctx.actor, perm, ref):
            raise PermissionDenied()
        return item

    def _to_out(self, doc: Document) -> DocumentOut:
        return DocumentOut(
            id=doc.id,
            item_id=doc.item_id,
            original_name=doc.original_name,
            content_type=doc.content_type,
            size_bytes=doc.size_bytes,
            status=doc.status,
            uploaded_by=doc.uploaded_by,
            created_at=doc.created_at,
        )
