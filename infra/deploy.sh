#!/usr/bin/env bash
# Updates the production stack on the server. See infra/README.md.
set -euo pipefail

cd "$(dirname "$0")/.."

# The app's containers never receive the superuser's password, so it is checked here.
if grep -Eq "^POSTGRES_PASSWORD=[\"']?dev[\"']?$" .env; then
    echo "POSTGRES_PASSWORD in .env is the public .env.example value; see infra/README.md" >&2
    exit 1
fi
if ! grep -Eq '^POSTGRES_APP_PASSWORD=.' .env; then
    echo "POSTGRES_APP_PASSWORD is missing from .env; see Database roles in infra/README.md" >&2
    exit 1
fi

git pull
# The backend containers run as uid 1000 (backend/Dockerfile) and write to ./data, and the
# emotions setup job to ./models. Docker creates a missing bind-mount directory as root, so
# create them first.
for dir in data models; do
    mkdir -p "$dir"
    if [ -n "$(find "$dir" ! -uid 1000 -print -quit)" ]; then
        echo "$dir/ and everything in it must be owned by uid 1000. Run: sudo chown -R 1000:1000 $dir" >&2
        exit 1
    fi
done
if ! docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build --wait; then
    echo "The deploy failed: see the error above. If a container is unhealthy, its log says why:" >&2
    echo "    docker compose -f docker-compose.yml -f docker-compose.prod.yml logs --tail=50 api worker-light worker-heavy ollama" >&2
    exit 1
fi
# Every build leaves the previous images untagged, and they would fill the disk. Dangling
# only (no -a): tagged images such as postgres and redis stay.
docker image prune -f
# The build cache (uv and npm layers) is separate from images; keep a week of it so the
# next build stays fast.
docker builder prune -f --filter until=168h
