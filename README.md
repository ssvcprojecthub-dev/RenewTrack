# RenewTrack

Renewal & compliance tracker for small businesses — record every licence, certificate,
policy and contract once, assign an owner, store the evidence, and get reminded and
escalated until it's renewed. *Nothing silently expires.*

> SSVC Internship Project 2026 · PRD v1.0 (21 Nov 2026) · Product Owner & Tech Lead: Venu Thota
>
> 📊 **Progress: [Project_Tracker.md](Project_Tracker.md)** (generated, updated automatically on every merged PR)

## Architecture at a glance

```
Browser (React SPA) ──► Edge proxy (TLS, headers, rate limit)
                          ├─► API (FastAPI /api/v1) ─┐
                          └─► Static SPA             │
Celery Beat (*/15 min) ─► Redis ─► Celery Worker ────┼─► PostgreSQL 16 (Row-Level Security)
                                     │               └─► S3-compatible private bucket
                                     └─► Email provider
```

Modular monolith, one backend image running `api` / `worker` / `beat`.
Read in order: [system architecture](docs/architecture/01-system-architecture.md) ·
[database](docs/architecture/02-database-design.md) · [API](docs/architecture/03-api-design.md) ·
[security](docs/architecture/04-security-architecture.md) ·
[domain rules & reminder engine](docs/architecture/05-domain-rules-and-reminder-engine.md) ·
[deployment](docs/architecture/06-deployment-and-operations.md) ·
[testing](docs/architecture/07-testing-strategy.md) · [ADRs](docs/adr/README.md)

## Repository layout

```
.
├── backend/                 FastAPI app, Celery workers, Alembic migrations, tests
│   ├── app/
│   │   ├── api/             HTTP layer: deps (auth, tenant, RBAC) + v1 routers
│   │   ├── services/        Use cases, transactions, audit, plan limits
│   │   ├── domain/          PURE business rules: status, recurrence, reminders, permissions, plans
│   │   ├── repositories/    All SQL — tenant-scoped by construction
│   │   ├── models/          SQLAlchemy 2.0 tables
│   │   ├── schemas/         Pydantic DTOs (OpenAPI source)
│   │   ├── integrations/    Email, object storage adapters
│   │   ├── workers/         Celery app, beat schedule, tasks
│   │   ├── core/            Settings, security, logging, errors, clock
│   │   ├── db/              Base, sessions, RLS binding
│   │   └── seeds/           Industry template seed data
│   ├── alembic/             Migrations + RLS helpers
│   └── tests/               unit · integration · api · isolation
├── frontend/                React + TS + Vite SPA (one feature folder per PRD screen)
├── infra/                   Server compose, edge nginx, Postgres roles, deploy/rollback/backup scripts
├── qa/                      Playwright E2E + a11y, Locust load, Postman, ZAP
├── tracker/                 Project tracker data + CLI (generates Project_Tracker.md)
├── docs/                    Architecture, ADRs, API contract, runbooks
├── project-workspace/       SSVC project management tree (00–12)
└── .github/                 CI, CD, CODEOWNERS, PR & issue templates
```

## Quick start

Prerequisites: Docker Desktop, Node 20, Python 3.11, `make` (or run the commands in the Makefile by hand).

Local Python tooling (tests outside Docker, QA suites, tracker import, git hooks):

```bash
python -m venv .venv && .venv\Scriptsctivate   # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pre-commit install
```

```bash
cp .env.example .env
make up          # db, redis, minio, mailpit, api, worker, beat, web
make migrate     # alembic upgrade head
make seed        # clinic / restaurant / school templates
```

| URL | What |
|-----|------|
| http://localhost:5173 | Web app |
| http://localhost:8000/api/v1/docs | API docs (OpenAPI) |
| http://localhost:8025 | Mailpit — every outgoing email lands here |
| http://localhost:9001 | MinIO console (documents bucket) |

## Everyday commands

| Command | Does |
|---------|------|
| `make test` | Backend tests + coverage |
| `make lint` | ruff, mypy, import-linter, eslint, tsc |
| `make revision m="..."` | New Alembic migration |
| `make lock` | Re-pin `backend/requirements*.txt` after editing `pyproject.toml` |
| `make e2e` / `make load` | Playwright / Locust |
| `make openapi` | Export API contract to `docs/api/openapi.json` |

## Non-negotiables

1. **Tenant isolation** — tenant tables are only queried through `TenantRepository`; RLS is on; isolation tests must pass.
2. **Server-side permissions** on every endpoint (`app/domain/permissions.py`). Hiding a button is not security.
3. **Dates** — expiry is a `date`, evaluated in the *location's* time zone; never call `date.today()` — use `core/clock.py`.
4. **Reminders are idempotent** — unique `(cycle, kind, offset, channel, recipient)`.
5. **No secrets in git**, no real customer data outside the pilot environment.

See [CONTRIBUTING.md](CONTRIBUTING.md) for workflow and Definition of Done.
