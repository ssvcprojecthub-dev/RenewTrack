"""Reminder tasks (docs/architecture/05-domain-rules-and-reminder-engine.md §4).

Tasks are thin: they open a session and call services. All rules live in
app.domain.reminders, which is unit-tested without a database.
"""

from __future__ import annotations

from uuid import UUID

import structlog
from sqlalchemy import select

from app.db.session import SystemSessionLocal, tenant_session
from app.integrations.email import get_email_sender
from app.models import Organization
from app.services.reminders import ReminderPlanner, close_stuck, deliver
from app.workers.celery_app import celery_app

log = structlog.get_logger()


@celery_app.task(name="reminders.plan")  # type: ignore[untyped-decorator]
def plan_reminders() -> int:
    """Record the reminders that are due and hand them to the workers."""
    with SystemSessionLocal() as session:
        organizations = session.scalars(select(Organization.id)).all()
    planned = 0
    for organization_id in organizations:
        try:
            with tenant_session(organization_id) as session:
                ids = ReminderPlanner(session, organization_id).plan()
            # Only after the commit: a worker may be quicker than this one.
            for id_ in ids:
                send_reminder.delay(str(organization_id), str(id_))
            planned += len(ids)
        except Exception:  # one organization must not hold up the others
            log.exception("reminders.plan_failed", organization_id=str(organization_id))
    log.info("reminders.planned", count=planned)
    return planned


@celery_app.task(name="reminders.send")  # type: ignore[untyped-decorator]
def send_reminder(organization_id: str, reminder_id: str) -> None:
    """Harmless to run twice: only a row that is still pending is sent."""
    wait = deliver(UUID(organization_id), UUID(reminder_id), get_email_sender())
    if wait is not None:
        send_reminder.apply_async((organization_id, reminder_id), countdown=wait)


@celery_app.task(name="reminders.detect_stuck")  # type: ignore[untyped-decorator]
def detect_stuck() -> int:
    """Log an error (-> Sentry alert) for reminders that went nowhere for an hour."""
    with SystemSessionLocal() as session, session.begin():
        return close_stuck(session)
