# ADR-0008: Docker Compose on a VPS with GitHub Actions CI/CD

- **Status:** Accepted
- **Date:** 2026-12-08
- **Deciders:** Venu Thota (Tech Lead)

## Context

PRD §13: Docker, GitHub Actions, small VPS or managed platform; staging deploy < 10 min; rollback tested.

## Decision

Images built per commit and tagged with the git SHA in GHCR. Merge to `main` auto-deploys to staging over SSH via `infra/scripts/deploy.sh` (pull → migrate → up → health check → auto-rollback). Tagged releases deploy to the pilot environment after manual approval in a GitHub Environment.

## Consequences

Immutable, reproducible deploys; rollback = redeploy previous SHA. Low cost and fully understandable by interns. Kubernetes is deliberately out of scope.

## Alternatives considered

Managed PaaS (Render/Railway/Fly — acceptable alternative if VPS ops becomes a bottleneck); Kubernetes (overkill).
