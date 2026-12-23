# 06 — Deployment, CI/CD & Operations

## 1. Branching & release model

- **Trunk-based** with short-lived branches: `feat/US-06-create-item`,
  `fix/RT-123-tz-calendar`, `chore/...`.
- `main` is protected: PR + 1 approving review (Tech Lead for schema/security
  changes via CODEOWNERS) + green CI. Squash merge.
- Conventional Commits (`feat:`, `fix:`, `docs:`...) → changelog.
- Release = git tag `vX.Y.Z` on `main`. Pilot deploys only tagged releases.

## 2. Pipeline

```mermaid
flowchart LR
  PR[Pull request] --> L[Lint & format<br/>ruff, mypy, eslint, prettier]
  L --> UT[Unit + API tests<br/>pytest + Postgres/Redis services<br/>coverage ≥ 70%]
  L --> FT[Frontend tests<br/>vitest + type-check]
  UT --> SEC[Security<br/>pip-audit, bandit, npm audit, gitleaks]
  FT --> SEC
  SEC --> B[Build Docker images]
  B --> M{merge to main?}
  M -- yes --> P[Push images<br/>ghcr.io/.../api:SHA, web:SHA]
  P --> DS[Deploy staging<br/>migrate → up -d → smoke]
  DS --> E2E[Playwright smoke on staging]
  E2E --> T{tag vX.Y.Z?}
  T -- yes, manual approval --> DP[Deploy pilot]
```

Target: merge → staging live in **< 10 minutes** (PRD §4.1).

Workflows: [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml),
[`.github/workflows/cd.yml`](../../.github/workflows/cd.yml).

### Enabling deploys

The deploy jobs are gated so CD does not fail before servers exist. Until enabled,
CD builds and publishes images to GHCR and skips deploy and smoke jobs. To enable:

1. In the `staging` (and later `pilot`) GitHub environment, add secrets
   `DEPLOY_SSH_KEY` (private key for the `deploy` user) and `DEPLOY_HOST`.
2. On each server, set `GITHUB_REPOSITORY` to the lowercase image path
   (`ssvcprojecthub-dev/renewtrack`) for `docker-compose.server.yml`.
3. Set the repository variable `DEPLOY_ENABLED` to `true`
   (Settings → Secrets and variables → Actions → Variables).

## 3. Deployment procedure (staging / pilot)

Performed by `infra/scripts/deploy.sh <env> <image_tag>` over SSH:

1. `docker compose pull` (images tagged by git SHA — immutable).
2. `docker compose run --rm migrate` (`alembic upgrade head`, then the industry templates).
3. `docker compose up -d api worker beat web` (rolling restart).
4. Poll `/health/ready` for 60 s; if it fails → automatic rollback.
5. Record deployed SHA in `/opt/renewtrack/.deployed` and keep the previous one.

### Rollback

`infra/scripts/rollback.sh <env>` redeploys the previous SHA. Because
migrations follow **expand → contract**, the previous image is always
compatible with the current schema. Rollback must be rehearsed at least once
before release (PRD §4.1).

## 4. Environments & configuration

| Variable | Example | Notes |
|----------|---------|-------|
| `ENVIRONMENT` | `staging` | `local`, `ci`, `staging`, `pilot` |
| `DATABASE_URL` | `postgresql+psycopg://renewtrack_app:...@db/renewtrack` | app role, RLS enforced |
| `DATABASE_SYSTEM_URL` | `postgresql+psycopg://renewtrack_system:...` | migrations & planner |
| `REDIS_URL` | `redis://redis:6379/0` | |
| `JWT_SECRET` | 64 random bytes | rotate per env |
| `S3_ENDPOINT_URL`, `S3_PUBLIC_ENDPOINT_URL` (only if browsers reach storage at a different address), `S3_REGION`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | | private bucket |
| `EMAIL_BACKEND` | `smtp` / `console` | `console` in local/ci |
| `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM` | | SPF + DKIM verified domain |
| `SENTRY_DSN` | | optional locally |
| `FORWARDED_ALLOW_IPS` | `172.16.0.0/12,192.168.0.0/16` | set in `docker-compose.server.yml`: which proxies to believe about a visitor's address (audit log, sign-in limits). Change it if the edge is not on a Docker network |
| `FRONTEND_URL` | `https://staging.renewtrack.app` | for links in emails |

The bucket has to exist, be private, and have:

- a CORS rule that allows `GET` and `PUT` with the `Content-Type` header from `FRONTEND_URL`;
- a lifecycle rule that deletes `uploads/` after one day (uploads that were never finished).

Full list: [`.env.example`](../../.env.example).

## 5. Observability

| Signal | Tool | Alert |
|--------|------|-------|
| Uptime | UptimeRobot / Better Stack on `/health` | down > 2 min |
| Errors | Sentry (API, worker, frontend) | new issue, spike |
| Reminder health | Structured log `reminder.stuck_pending` + daily metric `reminders_sent / reminders_due` | ratio < 99% |
| Logs | JSON to stdout → `docker logs` / Loki (optional) | — |
| Backups | Cron job exit code → healthchecks.io ping | missed ping |

## 6. Runbooks

Kept in `docs/runbooks/`:

- `deploy.md` — normal deploy & rollback
- `restore-database.md` — restore from nightly dump (time it!)
- `reminders-not-sending.md` — check beat, worker, queue depth, provider status
- `rotate-secrets.md`
- `onboard-pilot.md` — create org, import CSV, verify sending domain
