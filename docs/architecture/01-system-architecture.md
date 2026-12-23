# 01 — System Architecture

> Source of truth: PRD v1.0 (21 Nov 2026). This document turns the PRD into an
> engineering architecture. Decisions with alternatives are recorded as ADRs in
> [`docs/adr`](../adr).

## 1. Architectural drivers

The PRD's goals, NFRs, and risk register reduce to six drivers. Every design
choice below traces back to one of them.

| # | Driver | PRD source | Architectural response |
|---|--------|-----------|------------------------|
| D1 | **Tenant isolation** — one org must never see another's data | §9.3, Risk "Tenant data leak" | `organization_id` on every tenant table, enforced in a single repository layer + PostgreSQL Row-Level Security as a second line of defence ([ADR-0004](../adr/0004-multi-tenancy-shared-schema-rls.md)) |
| D2 | **Reminders never missed or duplicated** | §8.2, US-21, Risk "Missed or duplicate reminders" | Idempotent outbox: unique key `(item, cycle, offset, channel)` in `reminder_log`; scheduler and sender are separate, retry-safe jobs ([ADR-0005](../adr/0005-reminder-engine-idempotent-outbox.md)) |
| D3 | **Date correctness** (TZ, month-end, leap years, DST) | §9.6, US-08, US-18 | Expiry is a `DATE`, not a timestamp; status computed against the *location's* local date; pure, exhaustively unit-tested domain module (`app/domain`) |
| D4 | **Security by default** | §9.3, §8.3 | Server-side RBAC matrix, argon2id, short-lived JWT + rotating refresh cookie, private object storage with presigned URLs, append-only audit log |
| D5 | **Buildable by 4 interns in 8 weeks** | §1, §15 | Modular monolith, one language (Python) on the server, conventional layering, strong CI guardrails ([ADR-0001](../adr/0001-modular-monolith.md)) |
| D6 | **Operable** — repeatable deploy, rollback, backups | §4.1, §9.2, §14.3 | Docker images tagged by git SHA, GitHub Actions CI/CD, one-command rollback, nightly `pg_dump` with tested restore |

## 2. System context (C4 level 1)

```mermaid
flowchart LR
    owner([Owner / Admin<br/>Priya])
    mgr([Manager<br/>Ravi])
    staff([Staff<br/>Sana])
    consultant([Consultant<br/>Anil — stretch])

    subgraph RT[RenewTrack]
      sys[RenewTrack Platform]
    end

    email[(Transactional email<br/>provider — SMTP/API)]
    s3[(S3-compatible<br/>object storage)]
    sentry[(Error tracking<br/>+ uptime monitor)]

    owner & mgr & staff & consultant -->|HTTPS browser| sys
    sys -->|reminders, invites,<br/>password resets| email
    sys -->|private documents| s3
    sys -->|errors, health| sentry
    email -->|delivery / bounce webhooks| sys
```

## 3. Containers (C4 level 2)

```mermaid
flowchart TB
    browser[Browser — React SPA]

    subgraph edge[Edge]
      nginx[Nginx / Caddy<br/>TLS, static assets,<br/>rate-limit, gzip]
    end

    subgraph app[Application tier — same Docker image]
      api[API service<br/>FastAPI + Uvicorn/Gunicorn<br/>/api/v1]
      worker[Worker<br/>Celery — email send,<br/>CSV import, exports]
      beat[Scheduler<br/>Celery Beat — every 15 min:<br/>plan reminders & escalations]
    end

    subgraph data[Data tier]
      pg[(PostgreSQL 16<br/>RLS enabled)]
      redis[(Redis 7<br/>broker, rate-limit,<br/>cache)]
      s3[(Object storage<br/>private bucket)]
    end

    browser --> nginx
    nginx -->|/api/*| api
    nginx -->|/*| static[SPA build]
    api --> pg
    api --> redis
    api -->|presigned PUT/GET| s3
    beat -->|enqueue| redis
    worker --> redis
    worker --> pg
    worker --> s3
    worker -->|SMTP/API| email[(Email provider)]
```

**One image, three processes.** `api`, `worker`, and `beat` run the same
backend image with different commands. This keeps the build simple while
letting the reminder pipeline scale and fail independently of the web tier.

## 4. Backend components (C4 level 3)

The backend is a **modular monolith** organised by *layer* inside, with feature
modules expressed as routers/services. The dependency rule is strict and
enforced in review (and by `import-linter` in CI):

```
api (routers)  ──►  services  ──►  repositories  ──►  models / db
      │                │
      ▼                ▼
   schemas          domain   (pure functions; no I/O, no framework imports)
```

| Package | Responsibility | May import |
|---------|----------------|------------|
| `app/api/v1/routers` | HTTP only: parse, authorise (dependency), call one service, map to response schema | services, schemas, deps |
| `app/api/deps.py` | `get_db`, `get_current_user`, `require_permission(...)`, `TenantContext` | core, repositories |
| `app/schemas` | Pydantic v2 request/response DTOs; OpenAPI source | — |
| `app/services` | Use-case orchestration, transactions, audit writes, plan limits | domain, repositories, integrations |
| `app/domain` | **Pure business rules**: status calculation, recurrence, reminder offsets, permission matrix | stdlib only |
| `app/repositories` | All SQL. Every query is tenant-scoped through `TenantRepository` | models, db |
| `app/models` | SQLAlchemy 2.0 ORM tables | db |
| `app/integrations` | Email, object storage, (future) SMS/WhatsApp — behind interfaces | core |
| `app/workers` | Celery app, beat schedule, tasks (thin; call services) | services |
| `app/core` | Settings, security primitives, logging, errors | — |

Why this matters for interns: business rules in `domain/` can be unit-tested
with no database, which is where the PRD's riskiest logic (status, recurrence,
reminder offsets) lives.

## 5. Key runtime flows

### 5.1 Request lifecycle & tenant scoping

```mermaid
sequenceDiagram
    participant B as Browser
    participant N as Nginx
    participant A as FastAPI
    participant D as deps.get_tenant_context
    participant S as Service
    participant R as TenantRepository
    participant P as PostgreSQL

    B->>N: GET /api/v1/items?status=expired (Bearer JWT)
    N->>A: proxy (X-Request-ID)
    A->>D: decode JWT → user_id, org_id, role
    D->>P: SET LOCAL app.current_org = :org_id
    D->>D: load Membership (role, location_ids), check active
    A->>S: list_items(ctx, filters)
    S->>R: query(...)  — auto WHERE organization_id = ctx.org_id
    R->>P: SELECT ... (RLS policy also enforces org)
    P-->>A: rows
    A-->>B: 200 {data, meta: {page, total}}
```

### 5.2 Reminder pipeline

```mermaid
sequenceDiagram
    participant Beat as Celery Beat (*/15 min)
    participant Plan as plan_reminders task
    participant DB as PostgreSQL
    participant Q as Redis queue
    participant W as send_reminder task
    participant E as Email provider

    Beat->>Plan: tick
    Plan->>DB: find active cycles where local_today >= expiry - offset
    Plan->>DB: INSERT reminder_log (item, cycle, offset, channel) ON CONFLICT DO NOTHING
    Note over Plan,DB: Unique key = idempotency. Restart/retry cannot duplicate.
    Plan->>Q: enqueue send_reminder(log_id) for newly inserted rows only
    Q->>W: deliver
    W->>DB: SELECT ... FOR UPDATE SKIP LOCKED where status = 'pending'
    W->>E: send
    alt success
      W->>DB: status = sent, sent_at = now()
    else failure
      W->>DB: attempts += 1, status = failed / retry with backoff (max 3)
    end
```

Escalation uses the same table with `kind = 'escalation_manager' | 'escalation_owner'`
and offsets measured *after* expiry. Renewal closes the cycle, so its pending
rows are set to `cancelled` in the same transaction.

### 5.3 Document upload (direct-to-storage)

1. `POST /items/{id}/documents` → server checks permission, name, type and size, returns
   a presigned PUT URL (5 min TTL) for exactly that type and size, and a `document_id` in
   `pending` state. The URL writes to a temporary key under `uploads/`.
2. Browser uploads the file directly to object storage.
3. `POST /documents/{id}/complete` → server copies the object to its final key, which no
   URL can write to, and checks that copy: first bytes (**magic number**, the same type as
   declared) and size ≤ 10 MB. Then it is `active` and gets an audit entry. Invalid objects
   are deleted.
4. `GET /documents/{id}/link` → permission check → a presigned GET URL with 60 s TTL, to
   save the file or (`?inline=true`) to view it in a new tab at the storage's address.
   `GET /documents/{id}` redirects to the same URL for downloads.

MinIO is the storage in docker-compose. `LocalStorage` (a folder) is for tests only.

## 6. Deployment topology

| Environment | Purpose | Data | Deploy trigger |
|-------------|---------|------|----------------|
| `local` | Developer laptops | Seed/fake | `docker compose up` |
| `ci` | Ephemeral, GitHub Actions services | Fixtures | Every PR |
| `staging` | QA, demos | Synthetic only | Auto on merge to `main` |
| `pilot` | 3–5 real pilot businesses | Real (pilot) | Manual approval of a tagged release |

Staging and pilot are each a single VPS (2 vCPU / 4 GB) running
docker-compose behind Caddy/Nginx with TLS, managed Postgres (or containerised
with nightly off-box backups), and an S3-compatible bucket. See
[06-deployment-and-operations.md](06-deployment-and-operations.md).

## 7. Cross-cutting concerns

| Concern | Approach |
|---------|----------|
| Configuration | 12-factor; `pydantic-settings`; `.env` only locally; secrets in GitHub Environments / host env |
| Logging | JSON structured logs (`structlog`) with `request_id`, `org_id`, `user_id`; no PII in logs |
| Errors | One envelope: `{"error": {"code", "message", "details", "request_id"}}` |
| API versioning | Path prefix `/api/v1`; additive changes only within a version |
| Pagination | `?page=&page_size=` (max 100) → `meta.total`, `meta.page` |
| Time | All timestamps `timestamptz` in UTC; expiry/issue are `date`; display in location TZ |
| Observability | `/health` (liveness) and `/health/ready` (DB+Redis), Sentry, uptime monitor, Celery task metrics in logs |
| Rate limiting | Redis-backed limiter on `/auth/*` (login 5/min/IP+email; reset 3/hour) |
| Feature flags | Simple `settings.FEATURES_*` booleans for stretch scope (consultant portal, weekly summary) |

## 8. Scalability path (beyond MVP)

The MVP target (5,000 items/org, 50 concurrent users) fits comfortably in one
node. The architecture leaves room for growth without rewrites:
horizontal API replicas (stateless JWT), more Celery workers, read replica for
dashboards, partitioning `reminder_log` and `audit_log` by month, and
extracting the notification module into a service if channels multiply.
