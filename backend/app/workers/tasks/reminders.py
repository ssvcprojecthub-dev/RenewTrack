"""Reminder planner and sender (docs/architecture/05-domain-rules-and-reminder-engine.md §4).

Tasks are thin: they open a session and call services. All rules live in
app.domain.reminders, which is unit-tested without a database.
"""

from __future__ import annotations

import structlog

from app.workers.celery_app import celery_app

log = structlog.get_logger()

RETRY_BACKOFF_SECONDS = (60, 300, 1500)


@celery_app.task(name="reminders.plan")  # type: ignore[untyped-decorator]
def plan_reminders() -> int:
    """Insert due reminders into reminder_logs (ON CONFLICT DO NOTHING) and enqueue new ones.

    Implementation outline (Sprint 2, US-21/US-23):
      1. With the system session, select active cycles joined with item, location
         (timezone) and reminder rule, where the item is not archived.
      2. For each, today_local = local_today(clock, location.timezone);
         due = app.domain.reminders.due_reminders(expiry, today_local, rule).
      3. Resolve recipients: REMINDER -> responsible user;
         ESCALATION_MANAGER -> location manager; ESCALATION_OWNER -> org owners.
         Skip non-critical reminders for users who opted out.
      4. INSERT ... ON CONFLICT (cycle_id, kind, offset_days, channel, recipient_user_id)
         DO NOTHING RETURNING id  -> enqueue send_reminder.delay(id) for each id.
    """
    log.info("reminders.plan.tick")
    return 0


@celery_app.task(name="reminders.send", bind=True, max_retries=len(RETRY_BACKOFF_SECONDS))  # type: ignore[untyped-decorator]
def send_reminder(self, reminder_log_id: str) -> None:  # type: ignore[no-untyped-def]
    """Claim a pending row with FOR UPDATE SKIP LOCKED, send, record result.

    On TransientEmailError: attempts += 1 and self.retry(countdown=RETRY_BACKOFF_SECONDS[n]).
    On PermanentEmailError: status='bounced', notify org admins in-app.
    Rows not in 'pending' (e.g. cancelled by a renewal) are skipped silently.
    """
    log.info("reminders.send", reminder_log_id=reminder_log_id)


@celery_app.task(name="reminders.detect_stuck")  # type: ignore[untyped-decorator]
def detect_stuck() -> int:
    """Log an error (-> Sentry alert) for rows pending longer than 1 hour."""
    return 0
