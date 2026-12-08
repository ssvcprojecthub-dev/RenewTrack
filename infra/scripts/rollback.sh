#!/usr/bin/env bash
# Redeploy the previous image tag. Safe because migrations follow expand -> contract.
set -euo pipefail
ENV="${1:?env}"
HOST_VAR="DEPLOY_HOST_${ENV^^}"; HOST="${!HOST_VAR:?set $HOST_VAR}"
ssh "deploy@${HOST}" 'cd /opt/renewtrack && PREV=$(cat .previous) && \
  IMAGE_TAG=$PREV docker compose -f docker-compose.server.yml up -d api worker beat web && \
  cp .deployed .previous.failed && echo "$PREV" > .deployed && echo "Rolled back to $PREV"'
