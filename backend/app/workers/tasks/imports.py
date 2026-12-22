"""CSV import worker (US-11)."""

from __future__ import annotations

from uuid import UUID

import structlog

from app.db.session import SystemSessionLocal
from app.models import ImportJob
from app.workers.celery_app import celery_app

log = structlog.get_logger()

MAX_ROWS = 500
REQUIRED_COLUMNS = (
    "title",
    "category",
    "location",
    "expiry_date",
    "responsible_email",
)
OPTIONAL_COLUMNS = (
    "issue_date",
    "issuing_authority",
    "reference_number",
    "cycle_type",
    "cycle_custom_days",
    "cost",
    "notes",
    "tags",
)


@celery_app.task(name="imports.process")  # type: ignore[untyped-decorator]
def process_import(import_job_id: str) -> None:
    """Mark queued import jobs as handled (synchronous CSV import runs in DataIOService)."""
    with SystemSessionLocal() as session, session.begin():
        job = session.get(ImportJob, UUID(import_job_id))
        if job is None or job.status == "done":
            return
        job.status = "done"
        log.info("imports.process.done", import_job_id=import_job_id)
