"""Two populated organizations, each signed in through the real auth API."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.clock import system_clock
from app.core.security import hash_opaque_token
from app.db.session import SystemSessionLocal
from app.main import app
from app.models import (
    Category,
    ComplianceItem,
    Document,
    ImportJob,
    Invitation,
    ItemCycle,
    Location,
    MembershipLocation,
    Notification,
    ReminderLog,
    ReminderRule,
)


@dataclass
class Org:
    """One tenant. `marker` appears in every piece of its text data, so a leak is searchable."""

    marker: str
    id: UUID
    user_id: UUID
    membership_id: UUID
    token: str
    ids: dict[str, UUID] = field(default_factory=dict)

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


def _create_org() -> Org:
    marker = f"org{uuid4().hex[:12]}"
    http = TestClient(app)
    r = http.post(
        "/api/v1/auth/register",
        json={
            "organization_name": marker,
            "name": f"Owner {marker}",
            "email": f"{marker}@example.com",
            "password": "Str0ng-Password!",
            "timezone": "UTC",
        },
    )
    assert r.status_code == 201, r.text
    token, user = r.json()["access_token"], r.json()["user"]
    me = http.get("/api/v1/org/me", headers={"Authorization": f"Bearer {token}"}).json()
    org = Org(
        marker=marker,
        id=UUID(user["organization_id"]),
        user_id=UUID(user["id"]),
        membership_id=UUID(me["membership_id"]),
        token=token,
    )
    _populate(org)
    return org


def _populate(org: Org) -> None:
    """Put at least one row in every tenant table."""
    expiry = date(2027, 6, 30)
    with SystemSessionLocal() as s, s.begin():

        def add(row: Any) -> Any:
            s.add(row)
            s.flush()
            return row

        loc = add(Location(organization_id=org.id, name=f"Site {org.marker}", timezone="UTC"))
        cat = add(Category(organization_id=org.id, name=f"Cat {org.marker}"))
        item = add(
            ComplianceItem(
                organization_id=org.id,
                location_id=loc.id,
                category_id=cat.id,
                responsible_user_id=org.user_id,
                title=f"Item {org.marker}",
                current_expiry_date=expiry,
                tags=[],
            )
        )
        cycle = add(
            ItemCycle(organization_id=org.id, item_id=item.id, expiry_date=expiry, is_current=True)
        )
        item.current_cycle_id = cycle.id
        doc = add(
            Document(
                organization_id=org.id,
                item_id=item.id,
                storage_key=f"test/{org.marker}",
                original_name=f"{org.marker}.pdf",
                content_type="application/pdf",
                size_bytes=10,
                status="active",
                uploaded_by=org.user_id,
            )
        )
        note = add(
            Notification(
                organization_id=org.id,
                user_id=org.user_id,
                item_id=item.id,
                message=f"Note {org.marker}",
            )
        )
        invite = add(
            Invitation(
                organization_id=org.id,
                email=f"invite-{org.marker}@example.com",
                role="staff",
                token_hash=hash_opaque_token(org.marker),
                invited_by=org.user_id,
                expires_at=system_clock.now_utc() + timedelta(days=7),
                location_ids=[],
            )
        )
        add(
            MembershipLocation(
                organization_id=org.id, membership_id=org.membership_id, location_id=loc.id
            )
        )
        add(ReminderRule(organization_id=org.id, item_id=item.id, offsets_days=[30]))
        add(_reminder_log(org, item.id, cycle.id))
        add(ImportJob(organization_id=org.id, created_by=org.user_id, file_key="x", report=[]))
        org.ids = {
            "item_id": item.id,
            "document_id": doc.id,
            "location_id": loc.id,
            "member_id": org.membership_id,
            "invite_id": invite.id,
            "notification_id": note.id,
            "category_id": cat.id,
        }


def _reminder_log(org: Org, item_id: UUID, cycle_id: UUID) -> ReminderLog:
    return ReminderLog(
        organization_id=org.id,
        item_id=item_id,
        cycle_id=cycle_id,
        kind="reminder",
        offset_days=30,
        channel="email",
        recipient_user_id=org.user_id,
        scheduled_for=system_clock.now_utc() + timedelta(days=30),
    )


@pytest.fixture(scope="session")
def org_a() -> Org:
    return _create_org()


@pytest.fixture(scope="session")
def org_b() -> Org:
    return _create_org()


@pytest.fixture(scope="session")
def client_for() -> Iterator[Callable[[Org], TestClient]]:
    yield lambda org: TestClient(app, headers=org.headers, raise_server_exceptions=False)
