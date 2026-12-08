# ADR-0005: Reminder engine as an idempotent outbox on PostgreSQL + Celery

- **Status:** Accepted
- **Date:** 2026-12-08
- **Deciders:** Venu Thota (Tech Lead)

## Context

Missed or duplicate reminders are a High-impact risk (PRD §17.1). Reminders must be sent within 15 minutes of schedule in the location's time zone (US-21).

## Decision

Celery beat triggers a `plan_reminders` task every 15 minutes. It computes due reminders from pure domain rules and inserts them into `reminder_logs` with a unique key `(cycle_id, kind, offset_days, channel, recipient_user_id)` using `ON CONFLICT DO NOTHING`. Only newly inserted rows are enqueued to `send_reminder`, which claims rows with `FOR UPDATE SKIP LOCKED`, retries up to 3 times with backoff, and records the result.

## Consequences

The database, not the queue, is the source of truth: Redis loss or worker restart cannot cause duplicates, and a re-run of the planner self-heals missed ticks. Every send is auditable (PRD §8.2 delivery logging).

## Alternatives considered

APScheduler in-process (simplest, but couples reminders to API uptime and multiple API replicas would double-schedule); cron + script (no retries/backoff).
