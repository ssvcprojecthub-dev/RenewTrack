# ADR-0002: FastAPI + SQLAlchemy 2.0 + Alembic for the backend

- **Status:** Accepted
- **Date:** 2026-12-08
- **Deciders:** Venu Thota (Tech Lead)

## Context

PRD §13 offers FastAPI or Django REST Framework. The team is Python full-stack; the PRD requires an OpenAPI contract and strong validation.

## Decision

FastAPI with Pydantic v2 for schemas, SQLAlchemy 2.0 (typed ORM) with psycopg 3, Alembic for migrations.

## Consequences

OpenAPI is generated from code (PRD §9.5) and stays in sync. Explicit dependency injection (`Depends`) makes auth, tenant context and permission checks visible on each route. Cost: no built-in admin or auth — we build auth ourselves (≈3 days, in Sprint 1) and use SQLAdmin if an admin UI is needed.

## Alternatives considered

Django + DRF (strong batteries, but implicit queryset patterns make tenant scoping easier to forget, and OpenAPI is bolted-on).
