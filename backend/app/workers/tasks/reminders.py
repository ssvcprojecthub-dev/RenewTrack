"""Reminder planner and sender (docs/architecture/05-domain-rules-and-reminder-engine.md §4).

Tasks are thin and idempotent: all scheduling rules live in app.domain.reminders.
"""

from __future__ import annotations

import contextlib
from datetime import timedelta
from uuid import UUID

import structlog
from kombu.exceptions import KombuError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.clock import local_today, system_clock
from app.db.session import SystemSessionLocal
from app.domain.reminders import (
    ReminderKind,
    due_reminders,
    scheduled_for_utc,
)
from app.domain.reminders import (
    ReminderRule as DomainRule,
)
from app.integrations.email import (
    OutgoingEmail,
    PermanentEmailError,
    TransientEmailError,
    get_email_sender,
)
from app.models import (
    ComplianceItem,
    ItemCycle,
    Location,
    Membership,
    Notification,
    Organization,
    ReminderLog,
    ReminderRule,
    User,
)
from app.workers.celery_app import celery_app

log = structlog.get_logger()

RETRY_BACKOFF_SECONDS = (60, 300, 1500)


def _rule_for_item(
    session_rules: dict[tuple[UUID, UUID | None], ReminderRule],
    org_id: UUID,
    item_id: UUID,
) -> DomainRule:
    row = session_rules.get((org_id, item_id)) or session_rules.get((org_id, None))
    if row is None:
        return DomainRule()
    return DomainRule(
        offsets_days=tuple(row.offsets_days),
        overdue_repeat_days=row.overdue_repeat_days,
        escalate_owner_after_days=row.escalate_owner_after_days,
    )


@celery_app.task(name="reminders.plan")  # type: ignore[untyped-decorator]
def plan_reminders() -> int:
    """Insert due reminders into reminder_logs (ON CONFLICT DO NOTHING) and enqueue new ones."""
    created_ids: list[str] = []
    with SystemSessionLocal() as session, session.begin():
        rules_map: dict[tuple[UUID, UUID | None], ReminderRule] = {
            (r.organization_id, r.item_id): r for r in session.scalars(select(ReminderRule)).all()
        }
        items = session.scalars(
            select(ComplianceItem).where(
                ComplianceItem.archived_at.is_(None),
                ComplianceItem.current_cycle_id.is_not(None),
            )
        ).all()

        org_cache: dict[UUID, Organization | None] = {}
        loc_cache: dict[UUID, Location | None] = {}
        owner_cache: dict[UUID, list[UUID]] = {}

        for item in items:
            if item.organization_id not in org_cache:
                org_cache[item.organization_id] = session.get(Organization, item.organization_id)
            if item.location_id not in loc_cache:
                loc_cache[item.location_id] = session.get(Location, item.location_id)
            org = org_cache[item.organization_id]
            loc = loc_cache[item.location_id]
            tz = loc.timezone if loc else (org.default_timezone if org else "UTC")
            today = local_today(system_clock, tz)
            rule = _rule_for_item(rules_map, item.organization_id, item.id)
            due_list = due_reminders(item.current_expiry_date, today, rule)

            for due in due_list:
                recipients: list[UUID] = []
                if due.kind is ReminderKind.REMINDER:
                    recipients = [item.responsible_user_id]
                elif (
                    due.kind is ReminderKind.ESCALATION_MANAGER
                    and loc
                    and loc.manager_membership_id
                ):
                    mgr = session.get(Membership, loc.manager_membership_id)
                    if mgr and mgr.status == "active":
                        recipients = [mgr.user_id]
                elif due.kind is ReminderKind.ESCALATION_OWNER:
                    if item.organization_id not in owner_cache:
                        owner_cache[item.organization_id] = list(
                            session.scalars(
                                select(Membership.user_id).where(
                                    Membership.organization_id == item.organization_id,
                                    Membership.role == "owner",
                                    Membership.status == "active",
                                )
                            ).all()
                        )
                    recipients = owner_cache[item.organization_id]

                for recipient_id in recipients:
                    user = session.get(User, recipient_id)
                    if user is None or user.status != "active":
                        continue
                    if (
                        due.kind is ReminderKind.REMINDER
                        and due.offset_days > 7
                        and user.email_opt_out_noncritical
                    ):
                        continue
                    sched = scheduled_for_utc(due.due_on, tz)
                    stmt = (
                        pg_insert(ReminderLog)
                        .values(
                            organization_id=item.organization_id,
                            item_id=item.id,
                            cycle_id=item.current_cycle_id,
                            kind=due.kind.value,
                            offset_days=due.offset_days,
                            channel="email",
                            recipient_user_id=recipient_id,
                            scheduled_for=sched,
                            status="pending",
                            attempts=0,
                        )
                        .on_conflict_do_nothing(constraint="uq_reminder_logs_idempotency")
                        .returning(ReminderLog.id)
                    )
                    inserted_id = session.scalar(stmt)
                    if inserted_id is not None:
                        created_ids.append(str(inserted_id))
                        label = (
                            f"due in {due.offset_days} days"
                            if due.offset_days > 0
                            else f"overdue by {-due.offset_days} days"
                        )
                        session.add(
                            Notification(
                                organization_id=item.organization_id,
                                user_id=recipient_id,
                                item_id=item.id,
                                message=f"Reminder: {item.title} is {label}.",
                            )
                        )

    for rid in created_ids:
        with contextlib.suppress(KombuError, OSError):
            send_reminder.delay(rid)
    log.info("reminders.plan.tick", scheduled=len(created_ids))
    return len(created_ids)


@celery_app.task(name="reminders.send", bind=True, max_retries=len(RETRY_BACKOFF_SECONDS))  # type: ignore[untyped-decorator]
def send_reminder(self, reminder_log_id: str) -> None:  # type: ignore[no-untyped-def]
    """Claim a pending row with FOR UPDATE SKIP LOCKED, send email, record outcome."""
    with SystemSessionLocal() as session, session.begin():
        row = session.scalars(
            select(ReminderLog)
            .where(ReminderLog.id == UUID(reminder_log_id), ReminderLog.status == "pending")
            .with_for_update(skip_locked=True)
        ).one_or_none()
        if row is None:
            return
        item = session.get(ComplianceItem, row.item_id)
        cycle = session.get(ItemCycle, row.cycle_id)
        user = session.get(User, row.recipient_user_id)
        if item is None or cycle is None or not cycle.is_current or user is None:
            row.status = "cancelled"
            return

        label = (
            f"expires in {row.offset_days} days"
            if row.offset_days > 0
            else f"is overdue by {-row.offset_days} days"
        )
        try:
            msg_id = get_email_sender().send(
                OutgoingEmail(
                    to=user.email,
                    subject=f"RenewTrack reminder: {item.title} {label}",
                    text=(
                        f"Hi {user.name},\n\n"
                        f"'{item.title}' {label} (expiry date: {item.current_expiry_date}).\n"
                        "Please review and mark it renewed in RenewTrack once complete.\n"
                    ),
                )
            )
            row.status = "sent"
            row.sent_at = system_clock.now_utc()
            row.provider_message_id = msg_id
        except PermanentEmailError as exc:
            row.status = "bounced"
            row.last_error = str(exc)
        except TransientEmailError as exc:
            attempt = row.attempts
            row.attempts += 1
            row.last_error = str(exc)
            if attempt < len(RETRY_BACKOFF_SECONDS):
                raise self.retry(exc=exc, countdown=RETRY_BACKOFF_SECONDS[attempt]) from exc
            row.status = "failed"


@celery_app.task(name="reminders.detect_stuck")  # type: ignore[untyped-decorator]
def detect_stuck() -> int:
    """Log an error for rows pending longer than 1 hour."""
    cutoff = system_clock.now_utc() - timedelta(hours=1)
    with SystemSessionLocal() as session:
        rows = session.scalars(
            select(ReminderLog.id).where(
                ReminderLog.status == "pending",
                ReminderLog.scheduled_for < cutoff,
            )
        ).all()
    if rows:
        log.error("reminders.stuck", count=len(rows))
    return len(rows)
