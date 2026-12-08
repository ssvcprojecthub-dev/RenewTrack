# ADR-0003: React + Vite + TypeScript SPA

- **Status:** Accepted
- **Date:** 2026-12-08
- **Deciders:** Venu Thota (Tech Lead)

## Context

PRD §13 offers React or Django templates + HTMX. The product has interactive views (calendar, filters, wizard, notifications) and must be responsive.

## Decision

React 18 + TypeScript + Vite, TanStack Query for server state, React Router, React Hook Form + Zod, Tailwind CSS with an accessible component layer (Radix primitives). API types are generated from OpenAPI (`openapi-typescript`).

## Consequences

Generated types catch contract drift at compile time. The SPA is served as static files by the edge proxy. Cost: interns need React training (scheduled in week 1, see 09_Intern_Training).

## Alternatives considered

Django templates + HTMX (simpler, but weaker for the calendar/filter UX and splits templating knowledge from the API).
