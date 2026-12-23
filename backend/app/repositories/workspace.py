"""Tenant-scoped repositories for workspace resources."""

from __future__ import annotations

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


class ReminderLogRepository(TenantRepository[ReminderLog]):
    model = ReminderLog


class ReminderRuleRepository(TenantRepository[ReminderRule]):
    model = ReminderRule


class AuditLogRepository(TenantRepository[AuditLog]):
    model = AuditLog


class ImportJobRepository(TenantRepository[ImportJob]):
    model = ImportJob
