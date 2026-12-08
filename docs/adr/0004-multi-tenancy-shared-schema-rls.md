# ADR-0004: Shared schema with organization_id + PostgreSQL Row-Level Security

- **Status:** Accepted
- **Date:** 2026-12-08
- **Deciders:** Venu Thota (Tech Lead)

## Context

Tenant isolation is the top risk (PRD §9.3, §17.1). Options: database-per-tenant, schema-per-tenant, shared schema.

## Decision

Shared schema. Every tenant table has `organization_id NOT NULL`. Isolation is enforced twice: (1) `TenantRepository` adds the org filter to every query; (2) PostgreSQL RLS policies using `current_setting('app.current_org')`, set with `SET LOCAL` per request transaction. The app DB role has no BYPASSRLS. A dedicated isolation test suite runs in CI.

## Consequences

Cheapest to operate and migrate; supports the stretch consultant portal (a user with memberships in many orgs). A forgotten filter in code is caught by RLS; a misconfigured RLS policy is caught by the code filter and the tests.

## Alternatives considered

DB-per-tenant (strongest isolation, too costly to operate for an MVP); schema-per-tenant (migration fan-out complexity).
