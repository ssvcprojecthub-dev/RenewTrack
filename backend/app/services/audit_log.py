"""Reading the audit log (US-26). ``services/audit.py`` writes it."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select

from app.core.clock import normalize_timezone
from app.domain.audit import AREAS
from app.models import AuditLog, ComplianceItem, Document, Location, Membership, Organization, User
from app.repositories.items import ItemRepository
from app.repositories.locations import LocationRepository
from app.repositories.workspace import (
    AuditLogRepository,
    DocumentRepository,
    MembershipRepository,
)
from app.schemas.workspace import AuditLogOut, AuditLogQuery
from app.services.context import RequestContext


class AuditService:
    def __init__(self, ctx: RequestContext) -> None:
        self.ctx = ctx
        self.repo = AuditLogRepository(ctx.session, ctx.organization_id)
        self.items = ItemRepository(ctx.session, ctx.organization_id)
        self.documents = DocumentRepository(ctx.session, ctx.organization_id)
        self.locations = LocationRepository(ctx.session, ctx.organization_id)
        self.members = MembershipRepository(ctx.session, ctx.organization_id)

    def list(self, q: AuditLogQuery) -> tuple[Sequence[AuditLogOut], int]:
        stmt = self.repo.query()
        if q.area:
            stmt = stmt.where(or_(*(AuditLog.action.startswith(p) for p in AREAS[q.area])))
        if q.action:
            stmt = stmt.where(AuditLog.action == q.action)
        if q.actor_user_id:
            stmt = stmt.where(AuditLog.actor_user_id == q.actor_user_id)
        if q.date_from:
            stmt = stmt.where(AuditLog.created_at >= self._start_of(q.date_from))
        if q.date_to:
            stmt = stmt.where(AuditLog.created_at < self._start_of(q.date_to + timedelta(days=1)))
        if q.item_id:
            documents = (
                self.documents.query()
                .where(Document.item_id == q.item_id)
                .with_only_columns(Document.id)
            )
            stmt = stmt.where(
                or_(AuditLog.entity_id == q.item_id, AuditLog.entity_id.in_(documents))
            )
        stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        rows, total = self.repo.list(stmt, page=q.page, page_size=q.page_size)
        return self._with_names(rows), total

    def _start_of(self, day: date) -> datetime:
        """Midnight in the organization's time zone."""
        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        zone = ZoneInfo(normalize_timezone(org.default_timezone if org else "UTC"))
        return datetime.combine(day, time.min, tzinfo=zone).astimezone(UTC)

    def _with_names(self, rows: Sequence[AuditLog]) -> Sequence[AuditLogOut]:
        """Say who and what, as they are called now."""
        about: dict[str, set[UUID]] = {}
        for r in rows:
            if r.entity_id:
                about.setdefault(r.entity_type, set()).add(r.entity_id)
        session = self.ctx.session

        documents = session.scalars(
            self.documents.query().where(Document.id.in_(about.get("document", ())))
        )
        item_of = {d.id: d.item_id for d in documents}
        item_ids = about.get("compliance_item", set()) | set(item_of.values())
        titles = {
            i.id: i.title
            for i in session.scalars(self.items.query().where(ComplianceItem.id.in_(item_ids)))
        }
        user_of = {
            m.id: m.user_id
            for m in session.scalars(
                self.members.query().where(Membership.id.in_(about.get("membership", ())))
            )
        }
        # Only people named by this organization's own entries.
        user_ids = {r.actor_user_id for r in rows if r.actor_user_id}
        user_ids |= about.get("user", set()) | set(user_of.values())
        found = session.execute(select(User.id, User.name).where(User.id.in_(user_ids)))
        people = dict(found.tuples().all())
        places = {
            loc.id: loc.name
            for loc in session.scalars(
                self.locations.query().where(Location.id.in_(about.get("location", ())))
            )
        }
        orgs: dict[UUID, str] = {}
        if self.ctx.organization_id in about.get("organization", ()):
            org = session.get(Organization, self.ctx.organization_id)
            if org is not None:
                orgs[org.id] = org.name
        names = people | places | orgs | {m: people[u] for m, u in user_of.items() if u in people}

        out = []
        for r in rows:
            item_id = item_of.get(r.entity_id, r.entity_id) if r.entity_id else None
            known = item_id if item_id in titles else None
            out.append(
                AuditLogOut(
                    id=r.id,
                    actor_user_id=r.actor_user_id,
                    actor_name=people.get(r.actor_user_id) if r.actor_user_id else None,
                    action=r.action,
                    entity_type=r.entity_type,
                    entity_id=r.entity_id,
                    entity_name=names.get(r.entity_id) if r.entity_id else None,
                    item_id=known,
                    item_title=titles[known] if known else None,
                    changes=r.changes,
                    ip=str(r.ip) if r.ip is not None else None,
                    created_at=r.created_at,
                )
            )
        return out
