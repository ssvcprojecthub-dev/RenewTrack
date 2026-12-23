from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.domain.recurrence import CycleType
from app.domain.status import ItemStatus
from app.schemas.common import PageQuery, Schema

# The same limits for creating and editing; the database columns are no longer than this.
Title = Annotated[str, Field(min_length=2, max_length=200)]
MAX_CUSTOM_DAYS = 3650
CustomDays = Annotated[int, Field(ge=1, le=MAX_CUSTOM_DAYS)]
Authority = Annotated[str, Field(max_length=200)]
Reference = Annotated[str, Field(max_length=100)]
Cost = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Notes = Annotated[str, Field(max_length=5000)]
Tags = Annotated[
    list[Annotated[str, Field(min_length=1, max_length=50)]],
    Field(max_length=20),
]


class ItemCreate(Schema):
    """US-06. Required: title, category, location, expiry date, responsible person."""

    title: Title
    category_id: UUID
    location_id: UUID
    responsible_user_id: UUID
    expiry_date: date
    issue_date: date | None = None
    cycle_type: CycleType = CycleType.NONE
    cycle_custom_days: CustomDays | None = None
    issuing_authority: Authority | None = None
    reference_number: Reference | None = None
    cost: Cost | None = None
    notes: Notes | None = None
    tags: Tags = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate(self) -> ItemCreate:
        if self.issue_date and self.issue_date >= self.expiry_date:
            raise ValueError("issue_date must be earlier than expiry_date")
        if self.cycle_type is CycleType.CUSTOM and not self.cycle_custom_days:
            raise ValueError("cycle_custom_days is required for a custom cycle")
        return self


class ItemUpdate(Schema):
    title: Title | None = None
    category_id: UUID | None = None
    responsible_user_id: UUID | None = None
    cycle_type: CycleType | None = None
    cycle_custom_days: CustomDays | None = None
    issuing_authority: Authority | None = None
    reference_number: Reference | None = None
    cost: Cost | None = None
    notes: Notes | None = None
    tags: Tags | None = None

    @model_validator(mode="after")
    def _validate(self) -> ItemUpdate:
        for field in ("title", "category_id", "responsible_user_id", "cycle_type", "tags"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class RenewRequest(Schema):
    """US-09."""

    new_expiry_date: date
    issue_date: date | None = None
    # The recorded date was wrong and the certificate says an earlier one.
    confirm_earlier_date: bool = False

    @model_validator(mode="after")
    def _validate(self) -> RenewRequest:
        if self.issue_date and self.issue_date >= self.new_expiry_date:
            raise ValueError("issue_date must be earlier than new_expiry_date")
        return self


class ItemSort(StrEnum):
    EXPIRY = "expiry_date"  # most urgent first
    EXPIRY_DESC = "-expiry_date"
    TITLE = "title"
    TITLE_DESC = "-title"


class ItemFilterQuery(Schema):
    """Which items, and in what order (US-17). Filters combine: an item must match all of them."""

    status: ItemStatus | None = None
    location_id: UUID | None = None
    category_id: UUID | None = None
    responsible_user_id: UUID | None = None
    expiry_from: date | None = None
    expiry_to: date | None = None
    q: str | None = Field(default=None, max_length=100)
    include_archived: bool = False
    sort: ItemSort = ItemSort.EXPIRY


class ItemListQuery(ItemFilterQuery, PageQuery):
    pass


class ItemOut(BaseModel):
    id: UUID
    title: str
    location_id: UUID
    category_id: UUID
    responsible_user_id: UUID
    expiry_date: date
    cycle_type: CycleType
    status: ItemStatus
    days_until_expiry: int
    issuing_authority: str | None = None
    reference_number: str | None = None
    tags: list[str] = []
    archived: bool = False
