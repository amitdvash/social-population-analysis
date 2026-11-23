#!/bin/sh
# certbot deploy hook: nginx keeps the old certificate in memory until reloaded.
# Installed as a symlink in /etc/letsencrypt/renewal-hooks/deploy/, so resolve the
# real path to find the repository root.
set -e
cd "$(dirname "$(readlink -f "$0")")/../.."
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T nginx nginx -s reload
