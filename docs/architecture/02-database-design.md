# 02 — Database Design

PostgreSQL 16. Migrations via Alembic (`backend/alembic`). Naming: `snake_case`,
plural table names, `id` = UUID v4 (no guessable sequential IDs — PRD §US-14).

## 1. ER diagram

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ MEMBERSHIPS : has
    USERS ||--o{ MEMBERSHIPS : "belongs via"
    ORGANIZATIONS ||--o{ LOCATIONS : has
    MEMBERSHIPS }o--o{ LOCATIONS : "membership_locations"
    ORGANIZATIONS ||--o{ COMPLIANCE_ITEMS : owns
    LOCATIONS ||--o{ COMPLIANCE_ITEMS : "located at"
    USERS ||--o{ COMPLIANCE_ITEMS : "responsible for"
    COMPLIANCE_ITEMS ||--o{ ITEM_CYCLES : "history of"
    ITEM_CYCLES ||--o{ DOCUMENTS : "evidence for"
    COMPLIANCE_ITEMS ||--o{ DOCUMENTS : has
    ORGANIZATIONS ||--o{ REMINDER_RULES : "default rule"
    COMPLIANCE_ITEMS ||--o| REMINDER_RULES : "override"
    ITEM_CYCLES ||--o{ REMINDER_LOGS : schedules
    USERS ||--o{ NOTIFICATIONS : receives
    ORGANIZATIONS ||--o{ AUDIT_LOGS : records
    ORGANIZATIONS ||--o{ IMPORT_JOBS : runs
    ORGANIZATIONS ||--o{ INVITATIONS : sends
    ITEM_TEMPLATES ||--o{ TEMPLATE_ITEMS : contains
    ORGANIZATIONS ||--o{ CATEGORIES : "custom"

    ORGANIZATIONS {
      uuid id PK
      text name
      text plan "free|starter|pro|partner"
      text default_timezone "IANA"
      jsonb status_thresholds "{expiring_90:90,...}"
      timestamptz created_at
    }
    USERS {
      uuid id PK
      citext email UK
      text name
      text password_hash "argon2id"
      text status "active|deactivated|pending"
      timestamptz email_verified_at
      int failed_login_count
      timestamptz locked_until
    }
    MEMBERSHIPS {
      uuid id PK
      uuid organization_id FK
      uuid user_id FK
      text role "owner|admin|manager|staff|viewer"
      text status "active|deactivated"
    }
    LOCATIONS {
      uuid id PK
      uuid organization_id FK
      text name
      text address
      text timezone "IANA"
      uuid manager_membership_id FK "escalation target"
    }
    COMPLIANCE_ITEMS {
      uuid id PK
      uuid organization_id FK
      uuid location_id FK
      uuid category_id FK
      uuid responsible_user_id FK
      text title
      text issuing_authority
      text reference_number
      text cycle_type "none|monthly|quarterly|yearly|custom"
      int cycle_custom_days
      uuid current_cycle_id FK
      date current_expiry_date "denormalised for list/filter"
      numeric cost
      text notes
      text[] tags
      timestamptz archived_at
    }
    ITEM_CYCLES {
      uuid id PK
      uuid organization_id FK
      uuid item_id FK
      date issue_date
      date expiry_date
      timestamptz renewed_at
      uuid renewed_by FK
      bool is_current
    }
    DOCUMENTS {
      uuid id PK
      uuid organization_id FK
      uuid item_id FK
      uuid cycle_id FK
      text storage_key
      text original_name
      text content_type
      bigint size_bytes
      text status "pending|active"
      uuid uploaded_by FK
      timestamptz deleted_at
    }
    REMINDER_RULES {
      uuid id PK
      uuid organization_id FK
      uuid item_id FK "null = org default"
      int[] offsets_days "[90,60,30,14,7,1]"
      int overdue_repeat_days "3"
      int escalate_owner_after_days
    }
    REMINDER_LOGS {
      uuid id PK
      uuid organization_id FK
      uuid item_id FK
      uuid cycle_id FK
      text kind "reminder|escalation_manager|escalation_owner"
      int offset_days "negative = overdue"
      text channel "email|in_app"
      uuid recipient_user_id FK
      timestamptz scheduled_for
      timestamptz sent_at
      text status "pending|sending|sent|failed|bounced|cancelled"
      int attempts
      text last_error
    }
    NOTIFICATIONS {
      uuid id PK
      uuid organization_id FK
      uuid user_id FK
      uuid item_id FK
      text kind "reminder|escalation|undeliverable"
      text message
      timestamptz read_at
    }
    AUDIT_LOGS {
      bigint id PK
      uuid organization_id FK
      uuid actor_user_id FK
      text action
      text entity_type
      uuid entity_id
      jsonb changes "before/after summary"
      inet ip
      timestamptz created_at
    }
```

## 2. Integrity rules (enforced in the database, not only in code)

| Rule | Implementation |
|------|----------------|
| No duplicate reminders (PRD §8.2) | `UNIQUE (cycle_id, kind, offset_days, channel, recipient_user_id)` on `reminder_logs` |
| One default reminder schedule per org (US-20) | Partial unique index `ON reminder_rules(organization_id) WHERE item_id IS NULL` |
| One current cycle per item | Partial unique index `ON item_cycles(item_id) WHERE is_current` |
| Issue date before expiry (US-06) | `CHECK (issue_date IS NULL OR issue_date < expiry_date)` |
| One membership per user per org | `UNIQUE (organization_id, user_id)` |
| Unique email (US-01) | `citext` + `UNIQUE` |
| Audit log append-only (US-26) | Application role has `INSERT, SELECT` only on `audit_logs`; trigger rejects `UPDATE`/`DELETE` |
| Tenant consistency | Composite FKs `(organization_id, location_id) → locations(organization_id, id)` so an item can never point at another org's location |

## 3. Tenant isolation (defence in depth)

1. **Application layer** — every tenant repository extends `TenantRepository`,
   which injects `organization_id = :ctx_org` into every `select/update/delete`.
   Raw `session.execute` against tenant tables is banned by lint rule + review.
2. **Database layer** — Row-Level Security on every tenant table:

   ```sql
   ALTER TABLE compliance_items ENABLE ROW LEVEL SECURITY;
   ALTER TABLE compliance_items FORCE ROW LEVEL SECURITY;
   CREATE POLICY tenant_isolation ON compliance_items
     USING (organization_id = current_setting('app.current_org')::uuid);
   ```

   The API sets `SET LOCAL app.current_org = '<uuid>'` at the start of each
   request transaction. The app connects as `renewtrack_app` (no `BYPASSRLS`);
   migrations and the reminder planner use `renewtrack_system`, which is
   audited and never reachable from HTTP handlers.
3. **Tests** — `tests/isolation/` creates two orgs and asserts every endpoint
   returns 404 (not 403 — no existence leak) for the other org's IDs.

## 4. Indexes for the PRD performance targets

5,000 items/org, list p95 < 500 ms:

```sql
CREATE INDEX ix_items_org_expiry   ON compliance_items (organization_id, current_expiry_date) WHERE archived_at IS NULL;
CREATE INDEX ix_items_org_location ON compliance_items (organization_id, location_id);
CREATE INDEX ix_items_org_owner    ON compliance_items (organization_id, responsible_user_id);
CREATE INDEX ix_items_tags         ON compliance_items USING gin (tags);
CREATE INDEX ix_reminders_pending  ON reminder_logs (status, scheduled_for) WHERE status = 'pending';
CREATE INDEX ix_audit_org_time     ON audit_logs (organization_id, created_at DESC);
CREATE INDEX ix_notif_user_unread  ON notifications (user_id) WHERE read_at IS NULL;
CREATE INDEX ix_notif_user_created ON notifications (user_id, created_at);
```

Search (US-17) has no index of its own. It looks for parts of words, and only among one
organization's items, which `ix_items_org_expiry_active` finds. With 20 organizations of 5,000 items
each, every list, filter and search took 10–30 ms in the API (p95, December 2026, on a laptop).
`app/seeds/load_test.py` creates such an organization.

**Status is computed, not stored.** Status depends on "today in the location's
time zone", which changes daily. Storing it would need a nightly job and could
drift. Instead the list query derives status from `current_expiry_date` and the
location's local date (`(now() AT TIME ZONE l.timezone)::date`), which the
indexes above support. The dashboard uses one grouped query.

## 5. Migrations policy

- One Alembic revision per PR that changes schema; autogenerate, then hand-review.
- **Expand → migrate → contract** for any breaking change (never drop/rename a
  column in the same release that stops using it). This is what makes rollback safe.
- Migrations run as a one-off container (`alembic upgrade head`) before the new
  API containers start.
- Seed data (industry templates, default categories) lives in
  `backend/app/seeds/` and is idempotent.

## 6. Backup & retention

- Nightly `pg_dump -Fc` to off-box object storage, 14 daily + 8 weekly retained.
- Restore drill before release (PRD §14.3) — script `infra/scripts/restore_db.sh`.
- Soft-deleted documents purged from storage after 30 days by a weekly task. *Not built
  yet: until then, files of deleted documents stay in the storage.*
