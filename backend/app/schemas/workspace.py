"""Schemas for locations, organization, members, invites, templates, calendar, dashboard,
documents, notifications, settings, and audit log."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.domain.audit import AuditArea
from app.domain.recurrence import CycleType
from app.domain.status import ItemStatus
from app.schemas.common import PageMeta, PageQuery, Schema

# ---------- Categories ----------


class CategoryOut(BaseModel):
    id: UUID
    name: str
    is_custom: bool = False


class CategoryCreate(Schema):
    name: str = Field(min_length=2, max_length=100)


# ---------- Locations (US-04) ----------


class LocationCreate(Schema):
    name: str = Field(min_length=2, max_length=200)
    address: str | None = Field(default=None, max_length=500)
    timezone: str = "UTC"
    manager_membership_id: UUID | None = None


class LocationUpdate(Schema):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    address: str | None = Field(default=None, max_length=500)
    timezone: str | None = None
    manager_membership_id: UUID | None = None


class LocationOut(BaseModel):
    id: UUID
    name: str
    address: str | None = None
    timezone: str
    manager_membership_id: UUID | None = None
    created_at: datetime


# ---------- Organization & Team (US-03, US-05, US-27) ----------


_ORG_THRESHOLD_LIMITS: dict[str, tuple[int, int]] = {
    "expiring_7": (0, 365),
    "expiring_30": (1, 730),
    "expiring_90": (2, 1095),
}


class OrganizationOut(BaseModel):
    id: UUID
    name: str
    plan: str
    default_timezone: str
    status_thresholds: dict[str, int]
    created_at: datetime


class OrganizationUpdate(Schema):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    default_timezone: str | None = None
    status_thresholds: dict[str, int] | None = None

    @field_validator("status_thresholds", mode="before")
    @classmethod
    def _validate_status_thresholds(cls, value: object) -> object:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ValueError("status_thresholds must be an object mapping threshold names to ints")
        unknown = sorted(set(value) - set(_ORG_THRESHOLD_LIMITS))
        if unknown:
            raise ValueError(f"Unknown status threshold field(s): {', '.join(unknown)}")
        for key, raw in value.items():
            if isinstance(raw, bool) or not isinstance(raw, int):
                raise ValueError(f"Threshold '{key}' must be an integer")
            lo, hi = _ORG_THRESHOLD_LIMITS[key]
            if not (lo <= raw <= hi):
                raise ValueError(f"Threshold '{key}' must be between {lo} and {hi}")
        return value


class MemberOut(BaseModel):
    id: UUID
    user_id: UUID
    email: str
    name: str
    role: str
    status: str
    location_ids: list[UUID] = []
    created_at: datetime


class MemberUpdate(Schema):
    role: str | None = None
    status: str | None = None
    location_ids: list[UUID] | None = None


class MemberItemsOut(BaseModel):
    """How many active items someone is responsible for at one location."""

    location_id: UUID
    location_name: str
    items: int


class LocationAssignment(Schema):
    location_id: UUID
    member_id: UUID


class ReassignRequest(Schema):
    assignments: list[LocationAssignment] = Field(min_length=1, max_length=500)


class ReassignOut(BaseModel):
    reassigned: int


class InviteCreate(Schema):
    email: EmailStr
    role: str
    location_ids: list[UUID] = Field(default_factory=list)


class InviteOut(BaseModel):
    id: UUID
    email: str
    role: str
    location_ids: list[str] = []
    expires_at: datetime
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime


class MeOut(BaseModel):
    user_id: UUID
    email: str
    name: str
    organization_id: UUID
    organization_name: str
    plan: str
    membership_id: UUID
    role: str
    location_ids: list[UUID]
    permissions: list[str]
    email_opt_out_noncritical: bool


class MeUpdate(Schema):
    """US-21. Overdue reminders and escalations are always sent."""

    email_opt_out_noncritical: bool


# ---------- Templates (US-10) ----------


class TemplateItemOut(BaseModel):
    id: UUID
    title: str
    category: str
    default_cycle: str
    default_custom_days: int | None = None
    hint: str | None = None
    # Whether the location asked about has an active item with this title.
    already_there: bool = False


class TemplateOut(BaseModel):
    id: UUID
    industry: str
    name: str
    description: str | None = None
    items: list[TemplateItemOut] = []


class TemplateChoice(Schema):
    template_item_id: UUID
    expiry_date: date


class TemplateApplyRequest(Schema):
    """What applies to them, with the dates on their documents."""

    location_id: UUID
    responsible_user_id: UUID | None = None  # the user, if not given
    items: list[TemplateChoice] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _once_each(self) -> TemplateApplyRequest:
        if len({i.template_item_id for i in self.items}) != len(self.items):
            raise ValueError("choose each template item only once")
        return self


class TemplateApplyResponse(BaseModel):
    created_count: int
    item_ids: list[UUID]


# ---------- Item history (US-09) ----------


class ItemCycleOut(BaseModel):
    id: UUID
    issue_date: date | None = None
    expiry_date: date
    is_current: bool
    renewed_at: datetime | None = None
    renewed_by: UUID | None = None
    renewed_by_name: str | None = None
    created_at: datetime


class ItemDetailOut(BaseModel):
    id: UUID
    title: str
    location_id: UUID
    category_id: UUID
    responsible_user_id: UUID
    expiry_date: date
    issue_date: date | None = None
    cycle_type: CycleType
    cycle_custom_days: int | None = None
    # From the cycle (US-08). None: the user has to enter it.
    suggested_next_expiry: date | None = None
    status: ItemStatus
    days_until_expiry: int
    issuing_authority: str | None = None
    reference_number: str | None = None
    cost: Decimal | None = None
    notes: str | None = None
    tags: list[str] = []
    archived: bool = False
    archived_at: datetime | None = None
    acknowledged_at: datetime | None = Field(
        default=None, description="When someone said they are working on the overdue renewal"
    )
    acknowledged_by_name: str | None = None


# ---------- Calendar (US-18) ----------


class CalendarDayOut(BaseModel):
    date: date
    count: int
    items: list[dict[str, str]]


class CalendarOut(BaseModel):
    month: str
    days: list[CalendarDayOut]


# ---------- Documents (US-13, US-14, US-15) ----------


class DocumentInitRequest(Schema):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=100)
    size_bytes: int = Field(ge=1)  # the service refuses more than MAX_UPLOAD_BYTES


class DocumentInitResponse(BaseModel):
    document_id: UUID
    upload_url: str
    storage_key: str
    expires_in: int = 300


class DocumentOut(BaseModel):
    id: UUID
    item_id: UUID
    original_name: str
    content_type: str
    size_bytes: int
    status: str
    uploaded_by: UUID
    uploaded_by_name: str | None = None
    created_at: datetime


class DocumentLinkOut(BaseModel):
    url: str
    expires_in: int  # seconds


# ---------- Notifications (US-22) ----------


class NotificationOut(BaseModel):
    id: UUID
    item_id: UUID | None = None
    kind: str = Field(
        description="reminder, escalation, or undeliverable: an email that did not arrive"
    )
    message: str
    read_at: datetime | None = None
    created_at: datetime


class NotificationListOut(BaseModel):
    data: list[NotificationOut]
    unread_count: int = Field(description="Of all pages")
    meta: PageMeta


# ---------- Settings / Reminder Rules (US-20) ----------


class ReminderRuleOut(BaseModel):
    offsets_days: list[int]
    overdue_repeat_days: int
    escalate_owner_after_days: int


class ItemReminderRuleOut(ReminderRuleOut):
    custom: bool = Field(description="False: the item follows the organization's schedule")


class ReminderRuleUpdate(Schema):
    """Only what is sent changes. Days before expiry are sorted, and repeats dropped."""

    offsets_days: list[Annotated[int, Field(ge=1, le=365)]] | None = Field(
        default=None, min_length=1, max_length=10
    )
    overdue_repeat_days: int | None = Field(default=None, ge=1, le=30)
    escalate_owner_after_days: int | None = Field(default=None, ge=1, le=60)


# ---------- Audit Log (US-26) ----------


class AuditLogQuery(PageQuery):
    area: AuditArea | None = None
    action: str | None = Field(default=None, max_length=50, description="For example item.renewed")
    actor_user_id: UUID | None = Field(default=None, description="Who did it")
    item_id: UUID | None = Field(default=None, description="One item and its documents")
    # Whole days in the organization's time zone. The limits leave room for the day after.
    date_from: date | None = Field(default=None, ge=date(2000, 1, 1), le=date(2200, 1, 1))
    date_to: date | None = Field(default=None, ge=date(2000, 1, 1), le=date(2200, 1, 1))

    @model_validator(mode="after")
    def _in_order(self) -> AuditLogQuery:
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")
        return self


class AuditLogOut(BaseModel):
    id: int
    actor_user_id: UUID | None = None
    actor_name: str | None = None
    action: str
    entity_type: str
    entity_id: UUID | None = None
    entity_name: str | None = Field(default=None, description="The person or location")
    item_id: UUID | None = Field(default=None, description="The item, also of a document")
    item_title: str | None = None
    changes: dict[str, object] | None = None
    ip: str | None = None
    created_at: datetime


# ---------- Import Jobs (US-11) ----------


class ImportJobOut(BaseModel):
    id: UUID
    status: str
    rows_total: int
    rows_imported: int
    rows_failed: int
    report: list[dict[str, object]] = []
    created_at: datetime
