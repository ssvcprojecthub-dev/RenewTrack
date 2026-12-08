# Project Overview

**Product:** RenewTrack — renewal & compliance tracker for small businesses (working title)
**Outcome:** Deployed MVP validated with 3–5 pilot businesses in 8 weeks
**Product Owner / Tech Lead & DevOps:** Venu Thota
**Team:** 4 Python full-stack interns, 1 QA intern

## Objectives (PRD §3.1)
1. Sign up, add locations & team, record items with expiry dates and documents
2. Timely email + in-app reminders and escalations
3. Per-location dashboard: expired / expiring / healthy
4. Secure, tenant-isolated, tested, deployed via CI/CD
5. ≥ 3 pilots using real data with structured feedback

## Architecture at a glance
Modular-monolith FastAPI + PostgreSQL (RLS) + Celery/Redis + React SPA, Docker, GitHub Actions.
See `docs/architecture/01-system-architecture.md`.

## Milestones
| Week | Milestone |
|------|-----------|
| 1 | Go/no-go on idea after customer interviews; environments ready |
| 2 | PRD final, schema, API contract, wireframes, CI skeleton |
| 4 | Sprint 1 demo: auth, orgs, roles, locations, items CRUD on staging |
| 6 | Sprint 2 demo; **feature freeze** |
| 7 | Hardening complete; security & load tests passed |
| 8 | Release, QA sign-off, pilot onboarding, final demo & handover |
