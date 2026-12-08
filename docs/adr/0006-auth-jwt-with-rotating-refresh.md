# ADR-0006: Short-lived JWT access tokens + rotating refresh tokens

- **Status:** Accepted
- **Date:** 2026-12-08
- **Deciders:** Venu Thota (Tech Lead)

## Context

PRD requires secure session/token handling with expiry, lockout, and immediate effect of deactivation (US-02, US-05).

## Decision

15-minute HS256 access JWT in memory (Authorization header). 14-day opaque refresh token in an HttpOnly, Secure, SameSite=Strict cookie, stored hashed, rotated on each use with reuse detection. `get_current_user` re-checks membership status per request.

## Consequences

Stateless API scaling, no CSRF exposure on API calls, and deactivation takes effect within one request because membership status is checked on every call.

## Alternatives considered

Server-side sessions in Redis (also fine; chosen JWT because it simplifies the future consultant org-switch).
