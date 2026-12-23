# 07 — Testing Strategy

Mapped to PRD §14 and the delivery metrics in §4.1.

## 1. Test pyramid

| Layer | Owner | Tool | Location | Gate |
|-------|-------|------|----------|------|
| Unit — domain rules | Developers | pytest | `backend/tests/unit/` | 100% branch on `app/domain` |
| Integration — services/repos | Developers | pytest + real Postgres (CI service) | `backend/tests/integration/` | backend coverage ≥ 70% |
| API — every endpoint, +/- cases, authz | QA intern | pytest + httpx | `backend/tests/api/` | ≥ 90% endpoints covered |
| Tenant isolation | QA + Tech Lead | pytest, parametrised over all routes | `backend/tests/isolation/` | must pass to merge |
| Frontend unit/component | Developers | Vitest + Testing Library | `frontend/src/**/*.test.tsx` | — |
| E2E critical flows | Developers write, QA intern reviews | Playwright (Python), `make e2e` | `qa/e2e/` | 100% of critical flows; must pass in CI |
| Load | QA intern | Locust | `qa/load/` | 50 users, p95 < 500 ms |
| Security | QA + Tech Lead | ZAP baseline, bandit, pip-audit | CI + `qa/security/` | 0 High |
| Accessibility | QA intern | axe-core via Playwright | `qa/e2e/test_accessibility.py` | WCAG 2.1 AA basics on key flows |

## 2. Critical E2E flows (PRD §14.1)

1. Register → verify email → onboarding wizard
2. Login / logout / lockout after 5 failures
3. Add item (from scratch and from template)
4. Upload document → download it
5. Mark as renewed → history shows previous cycle → dashboard returns to healthy
6. Dashboard counts → click-through to filtered list
7. Invite user → accept → role applied

Tests, in `qa/e2e/`: 1 `test_registration.py`; 2 `test_login_and_reset.py`, `test_sessions.py`;
3 `test_items.py`, `test_templates.py`; 4 `test_documents.py`; 5 `test_renewal.py`;
6 `test_dashboard.py`, `test_item_search.py`; 7 `test_invitations.py`.

## 3. Specialised suites

| Suite | What it proves |
|-------|----------------|
| **Dates & TZ** | Status on the boundary days (0, 7, 8, 30, 31, 90, 91, -1); locations in `Asia/Kolkata`, `America/New_York` (DST), `Pacific/Kiritimati` (UTC+14); month-end and Feb 29 recurrence |
| **Reminder duplication** | Run planner twice / concurrently → exactly one row per key; renew mid-schedule → old pending rows cancelled; worker crash mid-send → at-most-once retry semantics recorded |
| **Upload abuse** | Wrong magic bytes, oversize, double extensions, SVG, empty file |
| **Isolation** | For every route with a path ID: Org B token + Org A ID → 404 |
| **RBAC** | Every permission × every role → expected 2xx / 403 |

## 4. Test data

- `factory_boy` factories in `backend/tests/factories.py`.
- Time is injected (`Clock` protocol) — **never** call `date.today()` in
  domain/services; tests freeze time with `time-machine`.
- Each test runs in a transaction rolled back at teardown.

## 5. Definition of Done (per story)

Copied from PRD §14.2 and enforced via the PR template:

- [ ] Code reviewed, merged via PR, CI green
- [ ] Unit tests written and passing
- [ ] OpenAPI updated (auto) and endpoint documented
- [ ] Acceptance criteria verified by QA on staging
- [ ] No open Critical/High bugs for the story

## 6. Bug severity

| Severity | Definition | Release impact |
|----------|------------|----------------|
| Critical | Data leak across tenants, data loss, reminders not sent, cannot log in | Blocks release |
| High | Core flow broken with no workaround | Blocks release |
| Medium | Core flow broken with workaround, wrong non-critical data | Documented |
| Low | Cosmetic | Backlog |
