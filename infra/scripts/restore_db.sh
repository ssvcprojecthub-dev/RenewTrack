#!/usr/bin/env bash
# Restore drill (must be done and timed before release — PRD §14.3).
# Usage: restore_db.sh <backup-object-key> <target-database-url>
set -euo pipefail
KEY="${1:?s3 key}"; TARGET="${2:?target db url}"
aws s3 cp "s3://${BACKUP_BUCKET:?}/${KEY}" /tmp/restore.dump --endpoint-url "${S3_ENDPOINT_URL:-}"
time pg_restore --clean --if-exists --no-owner --dbname "$TARGET" /tmp/restore.dump
psql "$TARGET" -c "SELECT count(*) AS items FROM compliance_items;"
