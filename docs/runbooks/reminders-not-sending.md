# Runbook — Reminders not sending

1. `docker compose ps beat worker` — both running?
2. Beat ticking? `docker compose logs beat | grep plan-reminders`; planner result: `docker compose logs worker | grep reminders.plan`
3. Queue depth: `docker compose exec redis redis-cli llen celery`
4. Pending backlog: `SELECT status, count(*) FROM reminder_logs WHERE scheduled_for < now() GROUP BY 1;`
5. Failures: `SELECT last_error, count(*) FROM reminder_logs WHERE status IN ('failed','bounced') GROUP BY 1;`
6. Provider status page / SPF-DKIM check.
Re-running the planner is always safe (idempotent — ADR-0005).
