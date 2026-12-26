"""Unit tests for GET/PATCH /org schemas and OrgService settings (RT-325). No database."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.errors import AppError, ErrorCode, NotFound, PermissionDenied
from app.domain.permissions import Actor, Role
from app.models import AuditLog
from app.schemas.workspace import OrganizationUpdate
from app.services.context import RequestContext
from app.services.workspace import OrgService

NOW = datetime(2026, 12, 24, 10, 0, tzinfo=UTC)


def _setup(*, role: Role = Role.OWNER, org_exists: bool = True, **org_overrides):
    org_id = uuid4()
    user_id = uuid4()
    org = (
        SimpleNamespace(
            id=org_id,
            name="Acme Clinic",
            plan="free",
            default_timezone="UTC",
            status_thresholds={"expiring_7": 7, "expiring_30": 30, "expiring_90": 90},
            created_at=NOW,
            **org_overrides,
        )
        if org_exists
        else None
    )
    session = MagicMock()
    session.get.side_effect = lambda _model, pk: org if org is not None and pk == org_id else None
    actor = Actor(user_id=user_id, role=role, location_ids=frozenset())
    ctx = RequestContext(
        session=session,
        actor=actor,
        organization_id=org_id,
        membership_id=uuid4(),
        ip="203.0.113.10",
    )
    service = OrgService(ctx)

    def audit_entries() -> list[AuditLog]:
        return [c.args[0] for c in session.add.call_args_list if isinstance(c.args[0], AuditLog)]

    return service, org, ctx, audit_entries


def test_get_org_returns_settings_and_raises_not_found_when_missing() -> None:
    service, org, _, _ = _setup()
    out = service.get_org()
    assert org is not None
    assert out.id == org.id
    assert out.name == "Acme Clinic"
    assert out.plan == "free"
    assert out.default_timezone == "UTC"
    assert out.status_thresholds == {"expiring_7": 7, "expiring_30": 30, "expiring_90": 90}

    missing_service, _, _, _ = _setup(org_exists=False)
    with pytest.raises(NotFound, match="Organization not found"):
        missing_service.get_org()


def test_update_org_partial_update_preserves_other_fields_and_records_audit() -> None:
    service, org, ctx, audit_entries = _setup()
    assert org is not None

    out = service.update_org(
        OrganizationUpdate(name="  Harbour Clinic  ", status_thresholds={"expiring_7": 10})
    )
    assert out.name == "Harbour Clinic"
    assert out.default_timezone == "UTC"
    assert out.status_thresholds == {"expiring_7": 10, "expiring_30": 30, "expiring_90": 90}

    entries = audit_entries()
    assert len(entries) == 1
    entry = entries[0]
    assert entry.action == "org.updated"
    assert entry.entity_type == "organization"
    assert entry.entity_id == org.id
    assert entry.organization_id == ctx.organization_id
    assert entry.actor_user_id == ctx.actor.user_id
    assert entry.ip == "203.0.113.10"
    assert entry.changes == {
        "name": {"from": "Acme Clinic", "to": "Harbour Clinic"},
        "status_thresholds": {
            "from": {"expiring_7": 7, "expiring_30": 30, "expiring_90": 90},
            "to": {"expiring_7": 10, "expiring_30": 30, "expiring_90": 90},
        },
    }


def test_update_org_normalizes_timezone_alias_and_skips_noop_audit() -> None:
    service, org, _, audit_entries = _setup()
    assert org is not None

    out = service.update_org(OrganizationUpdate(default_timezone="Asia/Calcutta"))
    assert out.default_timezone == "Asia/Kolkata"
    assert [e.changes for e in audit_entries()] == [
        {"default_timezone": {"from": "UTC", "to": "Asia/Kolkata"}}
    ]

    # Saving unchanged values creates no duplicate audit entry.
    service.update_org(OrganizationUpdate(name="Acme Clinic", default_timezone="Asia/Kolkata"))
    assert len(audit_entries()) == 1


@pytest.mark.parametrize("role", [Role.ADMIN, Role.MANAGER, Role.STAFF, Role.VIEWER])
def test_update_org_denies_non_owner_and_does_not_audit(role: Role) -> None:
    service, org, _, audit_entries = _setup(role=role)
    assert org is not None
    with pytest.raises(PermissionDenied):
        service.update_org(OrganizationUpdate(name="Blocked"))
    assert org.name == "Acme Clinic"
    assert audit_entries() == []


def test_update_org_missing_org_raises_not_found_without_audit() -> None:
    service, _, _, audit_entries = _setup(org_exists=False)
    with pytest.raises(NotFound, match="Organization not found"):
        service.update_org(OrganizationUpdate(name="Ghost Org"))
    assert audit_entries() == []


@pytest.mark.parametrize(
    "payload",
    [
        {"default_timezone": "Mars/Olympus"},
        {"status_thresholds": {"expiring_7": 30}},
        {"status_thresholds": {"expiring_30": 90}},
    ],
)
def test_update_org_invalid_domain_values_raise_422_without_audit(payload: dict) -> None:
    service, org, _, audit_entries = _setup()
    assert org is not None
    with pytest.raises(AppError) as exc:
        service.update_org(OrganizationUpdate(**payload))
    assert exc.value.status_code == 422
    assert exc.value.code is ErrorCode.VALIDATION_ERROR
    assert org.default_timezone == "UTC"
    assert org.status_thresholds == {"expiring_7": 7, "expiring_30": 30, "expiring_90": 90}
    assert audit_entries() == []


@pytest.mark.parametrize(
    "bad_body",
    [
        {"plan": "pro"},
        {"id": str(uuid4())},
        {"name": "   "},
        {"name": "A"},
        {"name": "x" * 201},
        {"status_thresholds": {"unknown_key": 10}},
        {"status_thresholds": {"expiring_7": True}},
        {"status_thresholds": {"expiring_7": -1}},
        {"status_thresholds": {"expiring_7": 366}},
        {"status_thresholds": {"expiring_30": 0}},
        {"status_thresholds": {"expiring_30": 731}},
        {"status_thresholds": {"expiring_90": 1}},
        {"status_thresholds": {"expiring_90": 1096}},
        {"status_thresholds": "invalid"},
    ],
)
def test_organization_update_schema_rejects_invalid_and_protected_fields(bad_body: dict) -> None:
    with pytest.raises(ValidationError):
        OrganizationUpdate(**bad_body)
