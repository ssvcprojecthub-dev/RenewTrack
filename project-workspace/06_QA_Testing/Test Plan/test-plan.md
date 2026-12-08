# Test Plan — RenewTrack MVP

## Scope
All "Must" stories (PRD §6.1). Out of scope: stretch items unless built.

## Approach
| Level | Tool | Owner | Exit criteria |
|-------|------|-------|---------------|
| Unit | pytest | Devs | domain 100% branch; backend ≥ 70% |
| API | pytest + httpx | QA | ≥ 90% endpoints incl. negative & authz cases |
| Tenant isolation | pytest | QA + TL | 100% pass, blocking |
| E2E | Playwright | QA | 7 critical flows automated |
| Load | Locust | QA | 50 users, p95 < 500 ms, 0 errors |
| Security | ZAP, bandit, pip-audit | QA + TL | 0 High |
| Accessibility | axe + manual keyboard | QA | No serious/critical on key flows |

## Environments
CI (ephemeral) → staging (synthetic data) → pilot (real, tagged releases only).

## Schedule
Weeks 3–6: test per story as it lands. Week 7: regression, load, security, a11y. Week 8: smoke, sign-off.

## Entry / exit
Entry: story merged & deployed to staging. Exit: PRD §14.3 release criteria.
