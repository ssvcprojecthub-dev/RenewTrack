from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.domain.recurrence import CycleType
from app.domain.status import ItemStatus
from app.schemas.common import PageQuery, Schema


class ItemCreate(Schema):
    """US-06. Required: title, category, location, expiry date, responsible person."""

    title: str = Field(min_length=2, max_length=200)
    category_id: UUID
    location_id: UUID
    responsible_user_id: UUID
    expiry_date: date
    issue_date: date | None = None
    cycle_type: CycleType = CycleType.NONE
    cycle_custom_days: int | None = Field(default=None, ge=1, le=3650)
    issuing_authority: str | None = Field(default=None, max_length=200)
    reference_number: str | None = Field(default=None, max_length=100)
    cost: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    notes: str | None = Field(default=None, max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _validate(self) -> ItemCreate:
        if self.issue_date and self.issue_date >= self.expiry_date:
            raise ValueError("issue_date must be earlier than expiry_date")
        if self.cycle_type is CycleType.CUSTOM and not self.cycle_custom_days:
            raise ValueError("cycle_custom_days is required for a custom cycle")
        return self


class ItemUpdate(Schema):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    category_id: UUID | None = None
    responsible_user_id: UUID | None = None
    cycle_type: CycleType | None = None
    cycle_custom_days: int | None = Field(default=None, ge=1, le=3650)
    issuing_authority: str | None = None
    reference_number: str | None = None
    cost: Decimal | None = None
    notes: str | None = None
    tags: list[str] | None = None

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

    @model_validator(mode="after")
    def _validate(self) -> RenewRequest:
        if self.issue_date and self.issue_date >= self.new_expiry_date:
            raise ValueError("issue_date must be earlier than new_expiry_date")
        return self


class ItemListQuery(PageQuery):
    """US-17 filters."""

    status: ItemStatus | None = None
    location_id: UUID | None = None
    category_id: UUID | None = None
    responsible_user_id: UUID | None = None
    expiry_from: date | None = None
    expiry_to: date | None = None
    q: str | None = Field(default=None, max_length=100)
    include_archived: bool = False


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
