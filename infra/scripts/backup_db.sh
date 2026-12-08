#!/usr/bin/env bash
# Nightly logical backup to off-box object storage (cron 02:00 UTC). PRD §9.2.
set -euo pipefail
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
FILE="/tmp/renewtrack-${STAMP}.dump"
pg_dump --format=custom --no-owner "${DATABASE_BACKUP_URL:?}" > "$FILE"
aws s3 cp "$FILE" "s3://${BACKUP_BUCKET:?}/db/${STAMP}.dump" --endpoint-url "${S3_ENDPOINT_URL:-}"
rm -f "$FILE"
[ -n "${HEALTHCHECK_PING_URL:-}" ] && curl -fsS "$HEALTHCHECK_PING_URL" >/dev/null
echo "backup ok: ${STAMP}"
