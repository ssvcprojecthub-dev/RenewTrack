"""Deleting documents (US-15, RT-249). No database."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.core.errors import NotFound, PermissionDenied
from app.domain.permissions import Actor, Role
from app.models import AuditLog, Document
from app.services.context import RequestContext
from app.services.documents import DocumentService

NOW = datetime(2027, 1, 15, 12, tzinfo=UTC)
HERE, ME = uuid4(), uuid4()


def setup(role=Role.OWNER, locations=(HERE,), responsible=ME, deleted_at=None):
    doc = Document(id=uuid4(), item_id=uuid4(), original_name="a.pdf", deleted_at=deleted_at)
    session = MagicMock()
    session.scalar.return_value = doc
    ctx = RequestContext(
        session=session,
        actor=Actor(user_id=ME, role=role, location_ids=frozenset(locations)),
        organization_id=uuid4(),
        membership_id=uuid4(),
    )
    service = DocumentService(ctx, clock=SimpleNamespace(now_utc=lambda: NOW))
    service.items = MagicMock()
    service.items.get.return_value = SimpleNamespace(
        id=doc.item_id, location_id=HERE, responsible_user_id=responsible
    )

    def audited():
        added = [c.args[0] for c in session.add.call_args_list]
        return [(a.action, a.entity_id, a.changes) for a in added if isinstance(a, AuditLog)]

    return service, doc, audited


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN, Role.MANAGER, Role.STAFF])
def test_deleting_keeps_the_row_and_records_who_and_when(role):
    service, doc, audited = setup(role)
    service.soft_delete(doc.id)
    assert (doc.deleted_at, doc.deleted_by) == (NOW, ME)
    assert audited() == [("document.deleted", doc.id, {"name": "a.pdf"})]


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"role": Role.VIEWER}, PermissionDenied),
        ({"role": Role.STAFF, "responsible": uuid4()}, PermissionDenied),
        ({"role": Role.MANAGER, "locations": ()}, NotFound),
    ],
)
def test_who_may_not_delete(changes, error):
    service, doc, audited = setup(**changes)
    with pytest.raises(error):
        service.soft_delete(doc.id)
    assert doc.deleted_at is None and audited() == []


def test_deleting_twice_is_refused():
    before = datetime(2027, 1, 1, tzinfo=UTC)
    service, doc, audited = setup(deleted_at=before)
    with pytest.raises(NotFound):
        service.soft_delete(doc.id)
    assert doc.deleted_at == before and audited() == []
