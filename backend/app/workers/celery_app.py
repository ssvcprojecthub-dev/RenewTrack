"""Celery app + beat schedule (ADR-0005).

Run:
  celery -A app.workers.celery_app worker -l info
  celery -A app.workers.celery_app beat   -l info
"""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "renewtrack",
    broker=settings.REDIS_URL,
    backend=None,
    include=["app.workers.tasks.reminders", "app.workers.tasks.imports"],
)
celery_app.conf.update(
    task_acks_late=True,  # redeliver if a worker dies mid-task; DB idempotency prevents dupes
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "plan-reminders": {
            "task": "reminders.plan",
            "schedule": float(settings.REMINDER_PLAN_INTERVAL_SECONDS),
        },
        "detect-stuck-reminders": {"task": "reminders.detect_stuck", "schedule": 3600.0},
    },
)
