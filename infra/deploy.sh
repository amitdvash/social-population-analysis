#!/usr/bin/env bash
# Updates the production stack on the server. See infra/README.md.
set -euo pipefail

cd "$(dirname "$0")/.."

git pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
# Every build leaves the previous images untagged, and they would fill the disk. Dangling
# only (no -a): tagged images such as postgres and redis stay.
docker image prune -f
# The build cache (uv and npm layers) is separate from images; keep a week of it so the
# next build stays fast.
docker builder prune -f --filter until=168h
