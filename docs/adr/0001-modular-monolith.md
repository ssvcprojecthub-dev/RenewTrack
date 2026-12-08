# ADR-0001: Modular monolith over microservices

- **Status:** Accepted
- **Date:** 2026-12-08
- **Deciders:** Venu Thota (Tech Lead)

## Context

A team of 4 interns + 1 QA has 8 weeks to ship a secure MVP for ≤ 5,000 items per org.

## Decision

Build one FastAPI application with strict internal layering (api → services → domain/repositories → models). The API, Celery worker and Celery beat run from the same image with different commands.

## Consequences

One deployable, one test suite, one set of migrations; trivial local setup. Module boundaries (enforced by import-linter) keep the option to extract the notification engine later. Risk: a slow worker task cannot block HTTP because it runs in a separate process.

## Alternatives considered

Microservices (rejected: operational cost far exceeds team capacity); Django monolith (viable, see ADR-0002).
