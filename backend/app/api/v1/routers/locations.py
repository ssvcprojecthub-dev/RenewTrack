"""Locations endpoints (US-04)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import Ctx, require_permission
from app.domain.permissions import Permission
from app.schemas.workspace import LocationCreate, LocationOut, LocationUpdate
from app.services.context import RequestContext
from app.services.workspace import LocationService

router = APIRouter(prefix="/locations", tags=["locations"])

CanManage = Annotated[RequestContext, Depends(require_permission(Permission.LOCATIONS_MANAGE))]


@router.get("", response_model=list[LocationOut], summary="List locations (US-04)")
def list_locations(ctx: Ctx) -> list[LocationOut]:
    return LocationService(ctx).list()


@router.post(
    "",
    response_model=LocationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create location (US-04)",
)
def create_location(ctx: CanManage, body: LocationCreate) -> LocationOut:
    return LocationService(ctx).create(body)


@router.patch("/{location_id}", response_model=LocationOut, summary="Update location (US-04)")
def update_location(ctx: CanManage, location_id: UUID, body: LocationUpdate) -> LocationOut:
    return LocationService(ctx).update(location_id, body)


@router.delete(
    "/{location_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete location (US-04)",
)
def delete_location(ctx: CanManage, location_id: UUID) -> None:
    LocationService(ctx).delete(location_id)
