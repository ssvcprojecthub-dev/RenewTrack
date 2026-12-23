"""CSV import/export service (US-11, US-19) with spreadsheet formula-injection protection."""

from __future__ import annotations

import csv
import io
import re
from datetime import date

from sqlalchemy import or_, select

from app.core.errors import AppError, ErrorCode, NotFound, PermissionDenied
from app.domain.permissions import Permission, Scope, scope_for
from app.domain.plans import LIMITS, Plan
from app.domain.recurrence import CycleType
from app.models import Category, Location, Organization
from app.repositories.items import CycleRepository, ItemRepository
from app.repositories.locations import LocationRepository
from app.repositories.workspace import ImportJobRepository
from app.schemas.items import MAX_CUSTOM_DAYS, ItemFilterQuery
from app.schemas.workspace import ImportJobOut
from app.services import audit
from app.services.context import RequestContext
from app.services.items import ItemService

MAX_IMPORT_ROWS = 500
MAX_IMPORT_BYTES = 2 * 1024 * 1024
CSV_HEADERS = [
    "title",
    "category",
    "location",
    "expiry_date",
    "issue_date",
    "cycle_type",
    "cycle_custom_days",
    "issuing_authority",
    "reference_number",
    "notes",
]


def _csv_safe(value: str | None) -> str:
    """Prefix leading formula chars with single quote (04-security-architecture.md §5)."""
    if not value:
        return ""
    if value[0] in {"=", "+", "-", "@", "\t", "\r"}:
        return f"'{value}"
    return value


class DataIOService:
    def __init__(self, ctx: RequestContext) -> None:
        self.ctx = ctx
        self.items = ItemRepository(ctx.session, ctx.organization_id)
        self.cycles = CycleRepository(ctx.session, ctx.organization_id)
        self.locations = LocationRepository(ctx.session, ctx.organization_id)
        self.jobs = ImportJobRepository(ctx.session, ctx.organization_id)

    def sample_csv(self) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(CSV_HEADERS)
        writer.writerow(
            [
                "Fire Safety Certificate",
                "Safety",
                "Main Office",
                "2027-03-31",
                "2026-04-01",
                "yearly",
                "",
                "City Fire Department",
                "FSC/2026/0042",
                "Annual inspection required",
            ]
        )
        return buf.getvalue()

    def export_csv(self, q: ItemFilterQuery | None = None) -> str:
        rows = self.ctx.session.scalars(
            ItemService(self.ctx).matching(q or ItemFilterQuery(), Permission.DATA_IMPORT_EXPORT)
        ).all()
        loc_map = {loc.id: loc.name for loc in self.ctx.session.scalars(self.locations.query())}
        cat_rows = self.ctx.session.scalars(
            select(Category).where(
                or_(
                    Category.organization_id == self.ctx.organization_id,
                    Category.organization_id.is_(None),
                )
            )
        ).all()
        cat_map = {c.id: c.name for c in cat_rows}

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(CSV_HEADERS)
        for item in rows:
            writer.writerow(
                [
                    _csv_safe(item.title),
                    _csv_safe(cat_map.get(item.category_id, "")),
                    _csv_safe(loc_map.get(item.location_id, "")),
                    item.current_expiry_date.isoformat(),
                    "",
                    item.cycle_type,
                    item.cycle_custom_days or "",
                    _csv_safe(item.issuing_authority),
                    _csv_safe(item.reference_number),
                    _csv_safe(item.notes),
                ]
            )
        return buf.getvalue()

    def import_csv(self, raw_bytes: bytes, filename: str) -> ImportJobOut:
        if len(raw_bytes) > MAX_IMPORT_BYTES:
            raise AppError(
                ErrorCode.DOCUMENT_TOO_LARGE,
                "CSV file exceeds the 2 MB limit.",
                status_code=413,
            )
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
        if len(rows) > MAX_IMPORT_ROWS:
            raise AppError(
                ErrorCode.IMPORT_TOO_MANY_ROWS,
                f"CSV import is limited to {MAX_IMPORT_ROWS} rows per upload.",
                status_code=422,
            )

        org = self.ctx.session.get(Organization, self.ctx.organization_id)
        if org is None:
            raise NotFound("Organization")
        limit = LIMITS[Plan(org.plan)].max_active_items
        current_count = self.items.active_count()

        # Only locations this user may import into; others are reported as unknown.
        scope = scope_for(self.ctx.actor.role, Permission.DATA_IMPORT_EXPORT)
        if scope is None:
            raise PermissionDenied()
        loc_stmt = self.locations.query()
        if scope is not Scope.ALL:
            loc_stmt = loc_stmt.where(Location.id.in_(self.ctx.actor.location_ids))
        loc_by_name = {
            loc.name.strip().lower(): loc for loc in self.ctx.session.scalars(loc_stmt).all()
        }
        report: list[dict[str, object]] = []
        imported = 0

        for idx, row in enumerate(rows, start=2):
            errors: list[str] = []
            title = (row.get("title") or "").strip()
            cat_name = (row.get("category") or "General").strip()
            loc_name = (row.get("location") or "").strip()
            expiry_raw = (row.get("expiry_date") or "").strip()
            issue_raw = (row.get("issue_date") or "").strip()
            cycle_raw = (row.get("cycle_type") or "").strip().lower() or CycleType.NONE.value

            if len(title) < 2:
                errors.append("title: at least 2 characters required")
            try:
                expiry_date = date.fromisoformat(expiry_raw)
            except ValueError:
                errors.append("expiry_date: expected YYYY-MM-DD")
                expiry_date = date.min
            issue_date: date | None = None
            if issue_raw:
                try:
                    issue_date = date.fromisoformat(issue_raw)
                except ValueError:
                    errors.append("issue_date: expected YYYY-MM-DD")
            if cycle_raw not in {c.value for c in CycleType}:
                errors.append(f"cycle_type: unknown value '{cycle_raw}'")
            custom_days: int | None = None
            if cycle_raw == CycleType.CUSTOM:
                days_raw = (row.get("cycle_custom_days") or "").strip()
                custom_days = int(days_raw) if re.fullmatch(r"[0-9]{1,4}", days_raw) else 0
                if not 1 <= custom_days <= MAX_CUSTOM_DAYS:
                    errors.append(
                        "cycle_custom_days: a custom cycle needs a whole number of days"
                        f" from 1 to {MAX_CUSTOM_DAYS}"
                    )

            loc = loc_by_name.get(loc_name.lower())
            if not loc_name and len(loc_by_name) == 1:
                loc = next(iter(loc_by_name.values()))
            if loc is None:
                errors.append(
                    f"location: '{loc_name}' was not found" if loc_name else "location: required"
                )

            if limit is not None and current_count + imported >= limit:
                errors.append(f"plan limit: maximum {limit} active items reached")

            if errors or loc is None:
                report.append({"line": idx, "errors": errors})
                continue

            cat = self.ctx.session.scalars(
                select(Category).where(
                    or_(
                        Category.organization_id == self.ctx.organization_id,
                        Category.organization_id.is_(None),
                    ),
                    Category.name == cat_name,
                )
            ).first()
            if cat is None:
                cat = Category(organization_id=self.ctx.organization_id, name=cat_name)
                self.ctx.session.add(cat)
                self.ctx.session.flush()

            item = self.items.add(
                location_id=loc.id,
                category_id=cat.id,
                responsible_user_id=self.ctx.actor.user_id,
                title=title,
                cycle_type=cycle_raw,
                cycle_custom_days=custom_days,
                current_expiry_date=expiry_date,
                issuing_authority=(row.get("issuing_authority") or "").strip() or None,
                reference_number=(row.get("reference_number") or "").strip() or None,
                notes=(row.get("notes") or "").strip() or None,
            )
            cycle = self.cycles.add(
                item_id=item.id,
                issue_date=issue_date if (issue_date and issue_date < expiry_date) else None,
                expiry_date=expiry_date,
                is_current=True,
            )
            item.current_cycle_id = cycle.id
            audit.record(
                self.ctx.session,
                organization_id=self.ctx.organization_id,
                actor_user_id=self.ctx.actor.user_id,
                action="item.created",
                entity_type="compliance_item",
                entity_id=item.id,
                changes={"title": title, "expiry_date": expiry_date.isoformat()},
                ip=self.ctx.ip,
            )
            imported += 1

        job = self.jobs.add(
            created_by=self.ctx.actor.user_id,
            file_key=f"inline/{filename}",
            status="done",
            rows_total=len(rows),
            rows_imported=imported,
            rows_failed=len(report),
            report=report,
        )
        audit.record(
            self.ctx.session,
            organization_id=self.ctx.organization_id,
            actor_user_id=self.ctx.actor.user_id,
            action="items.imported",
            entity_type="import_job",
            entity_id=job.id,
            changes={"imported": imported, "failed": len(report)},
            ip=self.ctx.ip,
        )
        return ImportJobOut(
            id=job.id,
            status=job.status,
            rows_total=job.rows_total,
            rows_imported=job.rows_imported,
            rows_failed=job.rows_failed,
            report=job.report,
            created_at=job.created_at,
        )

    def get_job(self, job_id: str) -> ImportJobOut:
        from uuid import UUID

        job = self.jobs.get(UUID(job_id))
        if job is None:
            raise NotFound("Import job")
        return ImportJobOut(
            id=job.id,
            status=job.status,
            rows_total=job.rows_total,
            rows_imported=job.rows_imported,
            rows_failed=job.rows_failed,
            report=job.report,
            created_at=job.created_at,
        )
