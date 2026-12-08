"""CSV import worker (US-11)."""

from __future__ import annotations

from app.workers.celery_app import celery_app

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
    """Validate every row (line-numbered errors), check plan quota for the valid rows,
    insert valid rows in one transaction, store the report on the ImportJob."""
    raise NotImplementedError("Sprint 2 — US-11")
