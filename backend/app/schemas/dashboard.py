"""Dashboard summary & organization threshold schemas (US-16)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import Schema


class StatusCountsOut(BaseModel):
    expired: int = 0
    expiring_7: int = 0
    expiring_30: int = 0
    expiring_90: int = 0
    healthy: int = 0
    archived: int = 0


class StatusThresholdsOut(BaseModel):
    expiring_7: int
    expiring_30: int
    expiring_90: int


class StatusThresholdsUpdate(Schema):
    """Organization-configurable status threshold boundaries (RT-253)."""

    expiring_7: int = Field(ge=0, le=365)
    expiring_30: int = Field(ge=1, le=730)
    expiring_90: int = Field(ge=2, le=1095)

    @model_validator(mode="after")
    def _validate_order(self) -> StatusThresholdsUpdate:
        if not (0 <= self.expiring_7 < self.expiring_30 < self.expiring_90):
            raise ValueError("Thresholds must satisfy 0 <= expiring_7 < expiring_30 < expiring_90")
        return self


class LocationSummaryOut(BaseModel):
    location_id: UUID
    location_name: str
    timezone: str
    counts: StatusCountsOut
    total_active: int


class DashboardSummaryOut(BaseModel):
    totals: StatusCountsOut
    total_active: int
    thresholds: StatusThresholdsOut
    locations: list[LocationSummaryOut]
