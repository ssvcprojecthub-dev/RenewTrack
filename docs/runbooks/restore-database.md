# Runbook — Restore database

1. Pick the dump: `aws s3 ls s3://$BACKUP_BUCKET/db/`
2. Restore into a **new** database first: `infra/scripts/restore_db.sh db/<stamp>.dump <target-url>`
3. Verify counts and log in as a test user.
4. Swap `DATABASE_URL` and restart `api worker beat`.
5. Record the time taken (PRD §14.3 requires a tested restore before release).
