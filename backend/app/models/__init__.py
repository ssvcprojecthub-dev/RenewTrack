"""Import every model so Alembic autogenerate sees the full metadata."""

from app.models.audit import AuditLog
from app.models.document import Document
from app.models.import_job import ImportJob
from app.models.item import Category, ComplianceItem, ItemCycle
from app.models.location import Location, MembershipLocation
from app.models.notification import Notification
from app.models.organization import Invitation, Membership, Organization
from app.models.reminder import ReminderLog, ReminderRule
from app.models.template import ItemTemplate, TemplateItem
from app.models.user import RefreshToken, User

__all__ = [
    "AuditLog",
    "Category",
    "ComplianceItem",
    "Document",
    "ImportJob",
    "Invitation",
    "ItemCycle",
    "ItemTemplate",
    "Location",
    "Membership",
    "MembershipLocation",
    "Notification",
    "Organization",
    "RefreshToken",
    "ReminderLog",
    "ReminderRule",
    "TemplateItem",
    "User",
]
