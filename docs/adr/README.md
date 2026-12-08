# Architecture Decision Records

Format: [MADR-lite](template.md). One decision per file; never edit an accepted ADR's decision — supersede it with a new ADR.

| ADR | Title | Status |
|-----|-------|--------|
| [0001](0001-modular-monolith.md) | Modular monolith over microservices | Accepted |
| [0002](0002-backend-fastapi-sqlalchemy.md) | FastAPI + SQLAlchemy 2.0 + Alembic for the backend | Accepted |
| [0003](0003-frontend-react-vite-typescript.md) | React + Vite + TypeScript SPA | Accepted |
| [0004](0004-multi-tenancy-shared-schema-rls.md) | Shared schema with organization_id + PostgreSQL Row-Level Security | Accepted |
| [0005](0005-reminder-engine-idempotent-outbox.md) | Reminder engine as an idempotent outbox on PostgreSQL + Celery | Accepted |
| [0006](0006-auth-jwt-with-rotating-refresh.md) | Short-lived JWT access tokens + rotating refresh tokens | Accepted |
| [0007](0007-object-storage-presigned-urls.md) | Private S3-compatible storage with presigned URLs | Accepted |
| [0008](0008-containerised-deploy-github-actions.md) | Docker Compose on a VPS with GitHub Actions CI/CD | Accepted |
