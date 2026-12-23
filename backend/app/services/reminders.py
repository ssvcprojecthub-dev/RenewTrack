"""Deciding which reminders to send, and sending them (US-21, ADR-0005).

``reminder_logs`` is the outbox. A row is ``pending`` until a worker claims it, ``sending``
while the email is on its way, then ``sent``, ``failed`` or ``bounced``. Claiming is committed
before the email leaves: a worker that dies half-way never causes a second email.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.clock import Clock, local_today, system_clock
from app.core.config import get_settings
from app.db.session import tenant_session
from app.domain.permissions import Actor, Permission, ResourceRef, Role, is_allowed
from app.domain.reminders import (
    DueReminder,
    ReminderKind,
    due_reminders,
    inbox_text,
    is_optional,
    reminder_day,
    responsible_text,
    scheduled_for_utc,
    when_text,
)
from app.integrations.email import (
    EmailSender,
    OutgoingEmail,
    PermanentEmailError,
    TransientEmailError,
)
from app.models import (
    ComplianceItem,
    ItemCycle,
    Location,
    Membership,
    Organization,
    ReminderLog,
    User,
)
from app.repositories.items import ItemRepository
from app.repositories.workspace import (
    MembershipLocationRepository,
    MembershipRepository,
    NotificationRepository,
    ReminderLogRepository,
    ReminderRuleRepository,
)
from app.services.mail import link_email
from app.services.reminder_rules import schedule_of

log = structlog.get_logger()

EMAIL = "email"
IN_APP = "in_app"
RETRY_BACKOFF_SECONDS = (60, 300, 1500)
# Longer than the longest wait between tries: a row this old has no task any more.
LOST_AFTER = timedelta(minutes=30)
STUCK_AFTER = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class Person:
    user_id: UUID
    name: str
    email: str
    role: Role
    opted_out: bool
    membership_id: UUID


def _active_people(session: Session, organization_id: UUID) -> dict[UUID, Person]:
    rows = session.execute(
        MembershipRepository(session, organization_id)
        .query()
        .join(User, User.id == Membership.user_id)
        .where(Membership.status == "active", User.status == "active")
        .with_only_columns(
            User.id,
            User.name,
            User.email,
            Membership.role,
            User.email_opt_out_noncritical,
            Membership.id,
        )
    )
    return {r[0]: Person(r[0], r[1], r[2], Role(r[3]), r[4], r[5]) for r in rows}


class Recipients:
    """Who hears about an item: the responsible person, and others once it is overdue."""

    def __init__(self, session: Session, organization_id: UUID) -> None:
        self.people = _active_people(session, organization_id)
        self.owners = [p for p in self.people.values() if p.role is Role.OWNER]
        self.locations: dict[UUID, set[UUID]] = defaultdict(set)
        for link in session.scalars(MembershipLocationRepository(session, organization_id).query()):
            self.locations[link.membership_id].add(link.location_id)

    def of(self, kind: ReminderKind, item: ComplianceItem, location: Location) -> list[Person]:
        # Someone must hear about it, also if the responsible person has left.
        responsible = self.people.get(item.responsible_user_id)
        reminded = [responsible] if responsible else self.owners
        if kind is ReminderKind.REMINDER:
            return reminded
        found = self._managers(location) if kind is ReminderKind.ESCALATION_MANAGER else self.owners
        # Not those who get the overdue reminders anyway.
        return [p for p in found if p not in reminded]

    def _managers(self, location: Location) -> list[Person]:
        """The one chosen for the location, or else everyone who manages it."""
        here = [p for p in self.people.values() if self._can_read(p, location.id)]
        chosen = [p for p in here if p.membership_id == location.manager_membership_id]
        return chosen or [p for p in here if p.role is Role.MANAGER]

    def _can_read(self, person: Person, location_id: UUID) -> bool:
        actor = Actor(person.user_id, person.role, frozenset(self.locations[person.membership_id]))
        return is_allowed(actor, Permission.ITEMS_READ, ResourceRef(location_id=location_id))


class ReminderPlanner:
    """Adds the reminders that are due in one organization. Safe to run at any time."""

    def __init__(
        self, session: Session, organization_id: UUID, clock: Clock = system_clock
    ) -> None:
        self.session = session
        self.organization_id = organization_id
        self.clock = clock
        self.logs = ReminderLogRepository(session, organization_id)
        self.notifications = NotificationRepository(session, organization_id)
        self.messages: dict[tuple[UUID, str], str] = {}  # by item and kind

    def plan(self) -> list[UUID]:
        """The emails that need a worker: new ones, and any whose task got lost.

        Notifications in the app need none: they are there once this is committed.
        """
        rows = self._without_older(list(self._due()))
        new: list[UUID] = []
        if rows:
            added = self.session.execute(
                insert(ReminderLog)
                .values(rows)
                .on_conflict_do_nothing(constraint="uq_reminder_logs_idempotency")
                .returning(
                    ReminderLog.id,
                    ReminderLog.channel,
                    ReminderLog.item_id,
                    ReminderLog.kind,
                    ReminderLog.recipient_user_id,
                )
            ).all()
            for id_, channel, item_id, kind, user_id in added:
                if channel == EMAIL:
                    new.append(id_)
                else:
                    self.notifications.add(
                        user_id=user_id,
                        item_id=item_id,
                        kind="reminder" if kind == ReminderKind.REMINDER else "escalation",
                        message=self.messages[item_id, kind],
                    )
        lost = self.session.scalars(
            self.logs.query()
            .where(
                ReminderLog.status == "pending",
                ReminderLog.updated_at < self.clock.now_utc() - LOST_AFTER,
            )
            .with_only_columns(ReminderLog.id)
        )
        return [*new, *(id_ for id_ in lost if id_ not in new)]

    def _due(self) -> Iterator[dict[str, Any]]:
        now = self.clock.now_utc()
        rules = {
            r.item_id: schedule_of(r)
            for r in self.session.scalars(
                ReminderRuleRepository(self.session, self.organization_id).query()
            )
        }
        default = rules.get(None, schedule_of(None))
        furthest = max(o for r in (default, *rules.values()) for o in r.offsets_days)
        recipients = Recipients(self.session, self.organization_id)
        items = self.session.execute(
            ItemRepository(self.session, self.organization_id)
            .query()
            .join(Location, Location.id == ComplianceItem.location_id)
            .join(ItemCycle, ItemCycle.id == ComplianceItem.current_cycle_id)
            .where(
                ComplianceItem.archived_at.is_(None),
                # Two days more, since dates differ between time zones.
                ComplianceItem.current_expiry_date <= now.date() + timedelta(days=furthest + 2),
            )
            .add_columns(Location, ItemCycle.acknowledged_at)
        )
        for item, location, acknowledged_at in items:
            tz, expiry = location.timezone, item.current_expiry_date
            days_left = (expiry - local_today(self.clock, tz)).days
            due_now = due_reminders(
                expiry,
                reminder_day(now, tz),
                rules.get(item.id, default),
                acknowledged_at.astimezone(ZoneInfo(tz)).date() if acknowledged_at else None,
            )
            for due in due_now:
                text = inbox_text(item.title, location.name, expiry, days_left)
                if due.kind is not ReminderKind.REMINDER:
                    responsible = recipients.people.get(item.responsible_user_id)
                    text += f" {responsible_text(responsible.name if responsible else None)}"
                self.messages[item.id, due.kind.value] = text
                for person in recipients.of(due.kind, item, location):
                    yield self._row(item, due, person, tz, IN_APP)
                    if not (person.opted_out and is_optional(due.kind, due.offset_days)):
                        yield self._row(item, due, person, tz, EMAIL)

    def _row(
        self, item: ComplianceItem, due: DueReminder, person: Person, tz: str, channel: str
    ) -> dict[str, Any]:
        return {
            "organization_id": self.organization_id,
            "item_id": item.id,
            "cycle_id": item.current_cycle_id,
            "kind": due.kind.value,
            "offset_days": due.offset_days,
            "channel": channel,
            "recipient_user_id": person.user_id,
            "scheduled_for": scheduled_for_utc(due.due_on, tz),
            "status": "pending" if channel == EMAIL else "sent",
            "sent_at": None if channel == EMAIL else self.clock.now_utc(),
        }

    def _without_older(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """After a schedule change, an earlier step can look new. Never go back to one.

        People hear of an escalation once: another day for it does not make it a new one.
        """
        latest: dict[tuple[Any, ...], int] = {}
        if rows:
            key = (
                ReminderLog.cycle_id,
                ReminderLog.kind,
                ReminderLog.channel,
                ReminderLog.recipient_user_id,
            )
            for *k, offset in self.session.execute(
                self.logs.query()
                .where(ReminderLog.cycle_id.in_({r["cycle_id"] for r in rows}))
                .with_only_columns(*key, func.min(ReminderLog.offset_days))
                .group_by(*key)
            ):
                latest[tuple(k)] = offset

        def is_new(r: dict[str, Any]) -> bool:
            sent = latest.get((r["cycle_id"], r["kind"], r["channel"], r["recipient_user_id"]))
            if sent is None:
                return True
            return bool(r["kind"] == ReminderKind.REMINDER.value and r["offset_days"] < sent)

        return [r for r in rows if is_new(r)]


class ReminderOutbox:
    """Claims one reminder and records what became of it."""

    def __init__(
        self, session: Session, organization_id: UUID, clock: Clock = system_clock
    ) -> None:
        self.session = session
        self.organization_id = organization_id
        self.clock = clock
        self.logs = ReminderLogRepository(session, organization_id)

    def claim(self, reminder_id: UUID) -> OutgoingEmail | None:
        """The email to send, or None if there is nothing (more) to do."""
        row = self.session.scalars(
            self.logs.query()
            .where(ReminderLog.id == reminder_id, ReminderLog.status == "pending")
            .with_for_update(skip_locked=True)
        ).one_or_none()
        if row is None:
            return None
        found = self.session.execute(
            ItemRepository(self.session, self.organization_id)
            .query()
            .join(Location, Location.id == ComplianceItem.location_id)
            .join(Organization, Organization.id == ComplianceItem.organization_id)
            .join(ItemCycle, ItemCycle.id == ComplianceItem.current_cycle_id)
            .where(
                ComplianceItem.id == row.item_id,
                ComplianceItem.archived_at.is_(None),
                ComplianceItem.current_cycle_id == row.cycle_id,
            )
            .add_columns(Location.name, Location.timezone, Organization.name, ItemCycle)
        ).one_or_none()
        people = _active_people(self.session, self.organization_id)
        person = people.get(row.recipient_user_id)
        # Renewed, archived or deactivated since the reminder was planned.
        if found is None or person is None:
            row.status = "cancelled"
            return None
        row.status = "sending"
        row.attempts += 1
        item, location, tz, organization, cycle = found
        days_left = (item.current_expiry_date - local_today(self.clock, tz)).days
        kind = ReminderKind(row.kind)
        if kind is not ReminderKind.REMINDER:
            responsible = people.get(item.responsible_user_id)
            extra = [responsible_text(responsible.name if responsible else None)]
            if cycle.acknowledged_at:
                helper = self.session.get(User, cycle.acknowledged_by)
                day = cycle.acknowledged_at.astimezone(ZoneInfo(tz)).date()
                extra.append(
                    f"{helper.name if helper else 'Someone'} said on {day.day} {day:%B %Y}"
                    " that they are working on it."
                )
            return escalation_email(
                item,
                location=location,
                organization=organization,
                person=person,
                kind=kind,
                days_left=days_left,
                extra=extra,
            )
        return reminder_email(
            item,
            location=location,
            organization=organization,
            person=person,
            days_left=days_left,
            optional=is_optional(kind, row.offset_days),
        )

    def sent(self, reminder_id: UUID, message_id: str | None) -> None:
        row = self._sending(reminder_id)
        row.status = "sent"
        row.sent_at = self.clock.now_utc()
        row.provider_message_id = message_id
        row.last_error = None

    def failed(self, reminder_id: UUID, error: str, *, retry: bool = False) -> int | None:
        """Records the failure. Returns the seconds to wait if it is to be tried again."""
        row = self._sending(reminder_id)
        row.last_error = error[:500]
        if retry and row.attempts <= len(RETRY_BACKOFF_SECONDS):
            row.status = "pending"
            return RETRY_BACKOFF_SECONDS[row.attempts - 1]
        row.status = "failed"
        log.error("reminder.failed", reminder_id=str(reminder_id), attempts=row.attempts)
        return None

    def bounced(self, reminder_id: UUID, error: str) -> None:
        """The address does not work: only the people who manage users can fix that."""
        row = self._sending(reminder_id)
        row.status, row.last_error = "bounced", error[:500]
        item = ItemRepository(self.session, self.organization_id).get(row.item_id)
        user = self.session.get(User, row.recipient_user_id)
        if item is None or user is None:
            return
        notifications = NotificationRepository(self.session, self.organization_id)
        for person in _active_people(self.session, self.organization_id).values():
            if person.role in (Role.OWNER, Role.ADMIN):
                notifications.add(
                    user_id=person.user_id,
                    item_id=item.id,
                    kind="undeliverable",
                    message=f"A reminder about “{item.title}” could not be delivered to"
                    f" {user.name}. Check their email address.",
                )

    def _sending(self, reminder_id: UUID) -> ReminderLog:
        return self.session.scalars(
            self.logs.query().where(ReminderLog.id == reminder_id).with_for_update()
        ).one()


def deliver(
    organization_id: UUID, reminder_id: UUID, sender: EmailSender, clock: Clock = system_clock
) -> int | None:
    """Send one reminder. Returns the seconds to wait if it should be tried again."""
    with tenant_session(organization_id) as session:
        email = ReminderOutbox(session, organization_id, clock).claim(reminder_id)
    if email is None:
        return None
    # No transaction is open while the mail server is talking.
    message_id, error = None, None
    try:
        message_id = sender.send(email)
    except Exception as exc:  # noqa: BLE001 - whatever it is, it goes into the log row
        error = exc
    with tenant_session(organization_id) as session:
        outbox = ReminderOutbox(session, organization_id, clock)
        if error is None:
            outbox.sent(reminder_id, message_id)
        elif isinstance(error, PermanentEmailError):
            outbox.bounced(reminder_id, str(error))
        else:
            retry = isinstance(error, TransientEmailError)
            return outbox.failed(reminder_id, f"{type(error).__name__}: {error}", retry=retry)
    return None


def close_stuck(session: Session, clock: Clock = system_clock) -> int:
    """Reminders of all organizations that went nowhere for an hour (system session).

    One left in ``sending`` belongs to a worker that died: nobody knows whether the email went
    out, so it is closed rather than sent again.
    """
    long_ago = clock.now_utc() - STUCK_AFTER
    abandoned = and_(ReminderLog.status == "sending", ReminderLog.updated_at < long_ago)
    waiting = and_(ReminderLog.status == "pending", ReminderLog.created_at < long_ago)
    stuck = session.execute(
        select(ReminderLog.id, ReminderLog.status).where(or_(abandoned, waiting))
    ).all()
    if stuck:
        session.execute(
            update(ReminderLog)
            .where(abandoned)
            .values(
                status="failed",
                last_error="The worker stopped while sending. The email may have been sent.",
            )
        )
        log.error("reminder.stuck_pending", count=len(stuck))
    return len(stuck)


def _about(item: ComplianceItem, location: str, days_left: int) -> list[str]:
    expiry = item.current_expiry_date
    lines = [
        f"“{item.title}” at {location} {when_text(days_left)}.",
        f"Expiry date: {expiry.day} {expiry:%B %Y}",
    ]
    if item.reference_number:
        lines.append(f"Reference number: {item.reference_number}")
    return lines


def escalation_email(
    item: ComplianceItem,
    *,
    location: str,
    organization: str,
    person: Person,
    kind: ReminderKind,
    days_left: int,
    extra: list[str],
) -> OutgoingEmail:
    base = get_settings().FRONTEND_URL.rstrip("/")
    reason = (
        f"a manager of {location}"
        if kind is ReminderKind.ESCALATION_MANAGER
        else f"an owner of {organization}"
    )
    return link_email(
        to=person.email,
        subject=f"Not renewed: {item.title} {when_text(days_left)}",
        intro=[*_about(item, location, days_left), *extra],
        button="Open the item",
        url=f"{base}/items/{item.id}",
        footer=[f"You get this as {reason}, because the item has not been renewed."],
    )


def reminder_email(
    item: ComplianceItem,
    *,
    location: str,
    organization: str,
    person: Person,
    days_left: int,
    optional: bool,
) -> OutgoingEmail:
    base = get_settings().FRONTEND_URL.rstrip("/")
    intro = _about(item, location, days_left)
    if days_left < 0:
        intro.append("Renew it as soon as possible, then record the new expiry date.")
    mine = person.user_id == item.responsible_user_id
    footer = [
        f"You are responsible for this item at {organization}."
        if mine
        else f"You get this as an owner of {organization}: the responsible person has left."
    ]
    if optional:
        footer.append(f"Choose which reminders you get: {base}/notifications")
    return link_email(
        to=person.email,
        subject=f"{item.title} {when_text(days_left)}",
        intro=intro,
        button="Open the item",
        url=f"{base}/items/{item.id}",
        footer=footer,
    )
