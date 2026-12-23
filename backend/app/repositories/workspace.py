"""Tenant-scoped repositories for workspace resources."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from sqlalchemy import update

from app.models import (
    AuditLog,
    Document,
    ImportJob,
    Invitation,
    Membership,
    MembershipLocation,
    Notification,
    ReminderLog,
    ReminderRule,
)
from app.repositories.base import TenantRepository


class MembershipRepository(TenantRepository[Membership]):
    model = Membership


class MembershipLocationRepository(TenantRepository[MembershipLocation]):
    model = MembershipLocation


class InvitationRepository(TenantRepository[Invitation]):
    model = Invitation


class DocumentRepository(TenantRepository[Document]):
    model = Document


class NotificationRepository(TenantRepository[Notification]):
    model = Notification

    def settle(
        self, item_id: UUID, now: datetime, kinds: Iterable[str] = ("reminder", "escalation")
    ) -> None:
        """Nobody has to act on these notifications about the item any more: mark them read."""
        self.session.execute(
            update(Notification)
            .where(
                Notification.organization_id == self.organization_id,
                Notification.item_id == item_id,
                Notification.kind.in_(kinds),
                Notification.read_at.is_(None),
            )
            .values(read_at=now)
        )


class ReminderLogRepository(TenantRepository[ReminderLog]):
    model = ReminderLog


class ReminderRuleRepository(TenantRepository[ReminderRule]):
    model = ReminderRule


class AuditLogRepository(TenantRepository[AuditLog]):
    model = AuditLog


class ImportJobRepository(TenantRepository[ImportJob]):
    model = ImportJob
