#!/usr/bin/env bash
# Deploy an immutable image tag to a server, with automatic rollback (docs/architecture/06 §3).
# Usage: deploy.sh <staging|pilot> <image_tag>
set -euo pipefail
ENV="${1:?env}"; TAG="${2:?image tag}"
HOST_VAR="DEPLOY_HOST_${ENV^^}"; HOST="${!HOST_VAR:?set $HOST_VAR}"
APP_DIR=/opt/renewtrack

ssh "deploy@${HOST}" bash -s -- "$TAG" <<'REMOTE'
set -euo pipefail
TAG="$1"; cd /opt/renewtrack
PREV="$(cat .deployed 2>/dev/null || true)"
export IMAGE_TAG="$TAG"
docker compose -f docker-compose.server.yml pull
docker compose -f docker-compose.server.yml run --rm migrate
docker compose -f docker-compose.server.yml up -d --remove-orphans api worker beat web edge
for i in $(seq 1 30); do
  if curl -fsS http://localhost/api/v1/health/ready -H "Host: localhost" >/dev/null; then
    echo "$PREV" > .previous; echo "$TAG" > .deployed; echo "Deployed $TAG"; exit 0
  fi
  sleep 2
done
echo "Health check failed — rolling back to $PREV" >&2
[ -n "$PREV" ] && IMAGE_TAG="$PREV" docker compose -f docker-compose.server.yml up -d api worker beat web
exit 1
REMOTE
