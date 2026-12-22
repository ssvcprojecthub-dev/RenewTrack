"""Aggregate v1 router. Order matters where paths overlap (static before /{id})."""

from fastapi import APIRouter

from app.api.v1.routers import (
    audit,
    auth,
    calendar,
    dashboard,
    data_io,
    documents,
    health,
    items,
    locations,
    notifications,
    org,
    settings,
    templates,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(org.router)
api_router.include_router(org.invites_router)
api_router.include_router(locations.router)
api_router.include_router(data_io.router)
api_router.include_router(items.router)
api_router.include_router(documents.router)
api_router.include_router(templates.router)
api_router.include_router(dashboard.router)
api_router.include_router(calendar.router)
api_router.include_router(notifications.router)
api_router.include_router(settings.router)
api_router.include_router(audit.router)
