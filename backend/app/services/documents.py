"""Document vault service (US-13, US-14, US-15) — private object storage (ADR-0007)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select

from app.core.clock import Clock, system_clock
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode, NotFound, PermissionDenied
from app.domain.documents import clean_filename, content_disposition, extension_matches
from app.domain.permissions import Permission, ResourceRef, is_allowed
from app.integrations.storage import (
    ALLOWED_CONTENT_TYPES,
    ObjectMissing,
    build_storage_key,
    build_upload_key,
    get_storage,
    sniff_content_type,
)
from app.models import ComplianceItem, Document, User
from app.repositories.items import ItemRepository
from app.repositories.workspace import DocumentRepository
from app.schemas.workspace import (
    DocumentInitRequest,
    DocumentInitResponse,
    DocumentLinkOut,
    DocumentOut,
)
from app.services import audit
from app.services.context import RequestContext


def _wrong_type(message: str) -> AppError:
    return AppError(ErrorCode.DOCUMENT_TYPE_NOT_ALLOWED, message, status_code=415)


def _too_large() -> AppError:
    return AppError(ErrorCode.DOCUMENT_TOO_LARGE, "File exceeds the 10 MB limit.", status_code=413)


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
        name = clean_filename(data.filename)
        if data.content_type not in ALLOWED_CONTENT_TYPES or not extension_matches(
            name, data.content_type
        ):
            raise _wrong_type("Only PDF, PNG, and JPEG files are allowed.")
        if data.size_bytes > get_settings().MAX_UPLOAD_BYTES:
            raise _too_large()
        key = build_upload_key(self.ctx.organization_id)
        doc = self.docs.add(
            item_id=item.id,
            cycle_id=item.current_cycle_id,
            storage_key=key,
            original_name=name,
            content_type=data.content_type,
            size_bytes=data.size_bytes,
            status="pending",
            uploaded_by=self.ctx.actor.user_id,
        )
        url = get_storage().presigned_put(key, data.content_type, data.size_bytes)
        return DocumentInitResponse(document_id=doc.id, upload_url=url, storage_key=key)

    def complete_upload(self, document_id: UUID) -> DocumentOut:
        doc = self._lock(document_id)
        item = self._load_item(doc.item_id, Permission.DOCUMENTS_WRITE)
        if doc.status == "active":  # the browser asks again when it missed the answer
            return self._to_out(doc)

        # The upload link still works for some minutes. So check a copy that no link can write
        # to: otherwise someone could replace the file after the check.
        storage = get_storage()
        uploaded, key = doc.storage_key, build_storage_key(self.ctx.organization_id, item.id)
        try:
            storage.copy(uploaded, key)
        except ObjectMissing:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "The file did not arrive. Please upload it again.",
                status_code=422,
            ) from None
        size = storage.size(key)
        error = None
        if size > get_settings().MAX_UPLOAD_BYTES:
            error = _too_large()
        elif size == 0 or sniff_content_type(storage.read_head(key)) != doc.content_type:
            error = _wrong_type("This file is not what its name says. Upload a PDF, PNG or JPEG.")
        storage.delete(uploaded)
        if error:
            storage.delete(key)
            raise error
        doc.storage_key = key
        doc.size_bytes = size
        doc.status = "active"
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="document.uploaded",
            entity_type="document",
            entity_id=doc.id,
            changes={"name": doc.original_name, "size_bytes": size},
            ip=self.ctx.ip,
        )
        return self._to_out(doc)

    def link(self, document_id: UUID, *, inline: bool = False) -> DocumentLinkOut:
        """A short-lived link to the file, to save it or (inline) to look at it."""
        doc = self.docs.get(document_id)
        if doc is None or doc.deleted_at is not None or doc.status != "active":
            raise NotFound("Document")
        self._load_item(doc.item_id, Permission.DOCUMENTS_READ)
        url = get_storage().presigned_get(
            doc.storage_key,
            doc.content_type,
            content_disposition(doc.original_name, inline=inline),
        )
        return DocumentLinkOut(url=url, expires_in=get_settings().PRESIGNED_GET_TTL_SECONDS)

    def soft_delete(self, document_id: UUID) -> None:
        """Hide it from everyone. The file itself stays in the storage."""
        doc = self._lock(document_id)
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

    def _lock(self, document_id: UUID) -> Document:
        doc = self.ctx.session.scalar(
            self.docs.query().where(Document.id == document_id).with_for_update()
        )
        if doc is None or doc.deleted_at is not None:
            raise NotFound("Document")
        return doc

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
        name = self.ctx.session.scalar(select(User.name).where(User.id == doc.uploaded_by))
        return DocumentOut(
            id=doc.id,
            item_id=doc.item_id,
            original_name=doc.original_name,
            content_type=doc.content_type,
            size_bytes=doc.size_bytes,
            status=doc.status,
            uploaded_by=doc.uploaded_by,
            uploaded_by_name=name,
            created_at=doc.created_at,
        )
