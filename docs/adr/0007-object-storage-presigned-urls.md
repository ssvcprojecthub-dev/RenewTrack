# ADR-0007: Private S3-compatible storage with presigned URLs

- **Status:** Accepted
- **Date:** 2026-12-08
- **Deciders:** Venu Thota (Tech Lead)

## Context

Documents must be private, type/size-validated on the server and served via short-lived links (US-13, US-14).

## Decision

Private bucket (MinIO locally, S3/R2/Spaces in staging/pilot). Upload: presigned PUT (5 min) then a server-side `complete` call that checks magic bytes and size. Download: permission check then 302 to a presigned GET (60 s). Object keys are server-generated.

## Consequences

Large files never pass through API workers; links are unguessable and expire. A `LocalStorage` adapter behind the same interface keeps tests and Sprint-1 development simple.

## Alternatives considered

Store files in Postgres (bloats backups); stream through API (simpler, but ties up workers).
