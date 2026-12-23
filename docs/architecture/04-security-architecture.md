# 04 — Security Architecture

Tenant isolation is the highest-risk area of the product (PRD §9.3). This page
is the security checklist QA signs off against before release.

## 1. Threat model (STRIDE summary)

| Threat | Example | Control |
|--------|---------|---------|
| **S**poofing | Credential stuffing on `/auth/login` | argon2id, 5 failures → 15 min lockout (US-02), Redis rate limit per IP + per email, generic error messages |
| **T**ampering | Staff edits another user's item by changing an ID | Server-side permission check on *every* request using the RBAC matrix + ownership check; no trust in client-sent `organization_id` |
| **R**epudiation | "I never archived that licence" | Append-only `audit_logs` with actor, IP, before/after |
| **I**nformation disclosure | Org A reads Org B's document | Repository tenant filter + PostgreSQL RLS + private bucket + 60 s presigned URLs + 404 for foreign IDs |
| **D**enial of service | 10,000-row CSV, 2 GB upload | 500-row and 2 MB limit on CSV, 10 MB per document enforced at Nginx *and* app, async import job |
| **E**levation of privilege | Manager invites themselves as Owner | Role hierarchy check: an actor can only grant roles ≤ their own, only Owner can grant Owner |

## 2. Authentication

| Item | Decision |
|------|----------|
| Password hashing | `argon2id` (`argon2-cffi`, default params: t=3, m=64 MiB, p=4) |
| Password policy | ≥ 10 chars, not in top-10k breached list, not equal to email (US-01) |
| Access token | JWT HS256, 15 min, claims: `sub`, `org`, `role`, `mid` (membership id), `jti`, `exp` |
| Refresh token | Opaque random 256-bit, stored **hashed** in DB, 14 days, rotated on every use; reuse of a rotated token revokes the whole family. The web app renews on page load and when an access token is refused, one request at a time across tabs (`frontend/src/api/session.ts`) |
| Email verification / reset / invite tokens | Random 256-bit, stored hashed, single-use; reset 30 min, invite 7 days, verify 48 h |
| Deactivation (US-05) | Membership `status=deactivated` → all refresh tokens revoked; access tokens die within 15 min (and `get_current_user` re-checks status each request) |
| CSRF | API uses Bearer tokens (not cookies) for state-changing calls; refresh cookie is `SameSite=Strict` and path-scoped |

## 3. Authorisation — RBAC matrix (PRD §8.3)

Implemented once in `backend/app/domain/permissions.py` and used by the
`require_permission()` FastAPI dependency. The frontend keeps a copy in
`frontend/src/features/auth/permissions.ts` (sidebar, page guards, buttons) and takes the
current role from `GET /org/me`, **but hiding is never the control.**

| Permission | Owner | Admin | Manager | Staff | Viewer |
|-----------|:----:|:----:|:----:|:----:|:----:|
| `org.manage` | ✔ | | | | |
| `users.manage` | ✔ | ✔ | | | |
| `locations.manage` | ✔ | ✔ | | | |
| `items.write` | ✔ | ✔ | ✔ (own locations) | ✔ (own items) | |
| `items.renew` | ✔ | ✔ | ✔ (own locations) | ✔ (own items) | |
| `documents.write` / `documents.delete` | ✔ | ✔ | ✔ (own locations) | ✔ (own items) | |
| `items.read` / `documents.read` | all | all | own locations | own locations | own locations |
| `data.import_export` | ✔ | ✔ | ✔ | | |
| `audit.read` | ✔ | ✔ | | | |

Scope rules: *own locations* = locations linked to the membership; *own items*
= `responsible_user_id = current user`.

## 4. Data protection

- HTTPS only (HSTS 1 year), TLS terminated at the edge proxy.
- Security headers at the edge: `Content-Security-Policy: default-src 'self'`
  (plus `connect-src` for the document storage),
  `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`,
  `X-Frame-Options: DENY`.
- Documents: private bucket, server-side encryption, object keys are
  `org/<org_id>/items/<item_id>/<uuid>` (not user-controlled), magic-byte check. Links fix
  the content type that was checked. Files open at the storage's address, never the app's.
- Secrets: `.env` locally (git-ignored); GitHub Environments secrets in CI/CD;
  host env vars on servers. `gitleaks` runs in CI and pre-commit.
- No real customer data outside the `pilot` environment. Staging uses
  `make seed` synthetic data only.
- PII in logs: emails are masked (`p***@example.com`), never log tokens or passwords.

## 5. Input handling

- Pydantic v2 validates every request body/query; `extra="forbid"`.
- SQLAlchemy parameterised queries only; no string-built SQL.
- React escapes output by default; `dangerouslySetInnerHTML` is lint-banned.
- CSV import: values starting with `= + - @` are prefixed with `'` on **export**
  to prevent spreadsheet formula injection.

## 6. Pre-release security checklist

- [ ] Tenant-isolation test suite green (every endpoint × foreign ID)
- [ ] RBAC test matrix green (every permission × every role)
- [ ] OWASP ZAP baseline scan on staging: no High findings
- [ ] `pip-audit` and `npm audit --omit=dev`: no High/Critical
- [ ] `bandit` clean (or documented exceptions)
- [ ] `gitleaks` clean on full history
- [ ] Upload abuse tests: renamed `.exe` → `.pdf`, 11 MB file, zip bomb image, SVG
- [ ] Rate limits verified on login and password reset
- [ ] Audit log covers: item create/update/archive/renew, document upload/delete, role changes, logins
- [ ] Backup restore drill completed and timed
