#!/usr/bin/env bash
# Nightly dump of the production database, run by cron. See Backups in infra/README.md.
set -euo pipefail

cd "$(dirname "$0")/.."

# The dumps hold password hashes.
umask 077
backup_dir="$HOME/backups/postgres"
compose=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)
partial=""

finish() {
    status=$?
    if [ -n "$partial" ]; then rm -f -- "$partial"; fi
    if [ "$status" -ne 0 ]; then
        echo "$(date '+%F %T') backup FAILED (exit $status), see the messages above" >&2
    fi
}
trap finish EXIT

mkdir -p "$backup_dir"
chmod 700 "$backup_dir"

# The container's own variables are expanded inside it, so no password reaches this shell.
# shellcheck disable=SC2016
db=$("${compose[@]}" exec -T db sh -c 'printf %s "$POSTGRES_DB"')
file="$backup_dir/$db-$(date +%F).dump"
partial=$(mktemp "$backup_dir/.partial.XXXXXX")
# shellcheck disable=SC2016
"${compose[@]}" exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$partial"
mv -- "$partial" "$file"

# Seven days are kept, today included. The date in the name counts, not the file's mtime.
oldest=$(date -d '6 days ago' +%F)
for old in "$backup_dir/$db"-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].dump; do
    day=${old%.dump}
    if [[ ${day: -10} < $oldest ]]; then rm -- "$old"; fi
done

echo "$(date '+%F %T') backup OK $file ($(du -h "$file" | cut -f1))"
