#!/usr/bin/env bash
# Deploys one version of main to the production server: the images the main workflow built
# for it, never a build on the server. See "Deploy" in infra/README.md.
#
# Usage: infra/deploy.sh [pr-<N> | <commit sha>]   (empty: the newest commit on main)
#
# Every check runs before anything on the server changes; a refusal leaves it as it was.
set -euo pipefail

readonly IMAGE_PREFIX=ghcr.io/amitdvash/social-population-analysis
readonly HEALTH_URL=https://social-analysis.cis.bgu.ac.il/api/health
# Through nginx and TLS, but to this host: the server may not reach its own public address.
readonly HEALTH_RESOLVE=social-analysis.cis.bgu.ac.il:443:127.0.0.1

fail() {
    echo "$*" >&2
    exit 1
}

compose() {
    docker compose -f docker-compose.yml -f docker-compose.prod.yml "$@"
}

# Prints the full SHA of the commit on origin/main that the version names.
resolve_version() {
    local version=$1 sha pr
    if [ -z "$version" ]; then
        git rev-parse origin/main
        return
    fi
    if [[ $version =~ ^pr-([0-9]+)$ ]]; then
        pr=${BASH_REMATCH[1]}
        # A squash merge's subject ends with "(#<PR>)", after any issue number before it.
        sha=$(git log --first-parent --format='%H %s' origin/main |
            grep -E -m1 "\(#${pr}\)$" | cut -d' ' -f1) || true
        [ -n "$sha" ] || fail "No commit on main comes from PR #$pr."
    elif [[ $version =~ ^[0-9a-f]{7,40}$ ]]; then
        sha=$(git rev-parse --verify --quiet "${version}^{commit}") ||
            fail "There is no commit $version."
    else
        fail "The version must be pr-<N>, a commit SHA, or empty for the newest commit on main; got: $version"
    fi
    git merge-base --is-ancestor "$sha" origin/main || fail "Commit $sha is not on main."
    echo "$sha"
}

images_exist() {
    local sha=$1 image
    for image in api nginx; do
        docker manifest inspect "$IMAGE_PREFIX/$image:sha-$sha" >/dev/null 2>&1 || return 1
    done
}

running_job_count() {
    # shellcheck disable=SC2016  # expanded by the db container's shell, from its environment
    compose exec -T db sh -c 'psql -X -v ON_ERROR_STOP=1 -tA -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
        <<<"SELECT count(*) FROM jobs WHERE status = 'running';"
}

site_is_healthy() {
    local attempt
    for attempt in $(seq 30); do
        if curl -fs --max-time 10 -o /dev/null --resolve "$HEALTH_RESOLVE" "$HEALTH_URL"; then
            return 0
        fi
        echo "Health check $attempt/30 failed, retrying in 10 s"
        sleep 10
    done
    return 1
}

main() {
    cd "$(dirname "$0")/.."

    # The app's containers never receive the superuser's password, so it is checked here.
    if grep -Eq "^POSTGRES_PASSWORD=[\"']?dev[\"']?$" .env; then
        fail "POSTGRES_PASSWORD in .env is the public .env.example value; see infra/README.md"
    fi
    if ! grep -Eq '^POSTGRES_APP_PASSWORD=.' .env; then
        fail "POSTGRES_APP_PASSWORD is missing from .env; see Database roles in infra/README.md"
    fi

    # The backend containers run as uid 1000 (backend/Dockerfile) and write to ./data.
    # Docker creates a missing bind-mount directory as root, so create it first.
    mkdir -p data
    if [ -n "$(find data ! -uid 1000 -print -quit)" ]; then
        fail "data/ and everything in it must be owned by uid 1000. Run: sudo chown -R 1000:1000 data"
    fi

    git fetch --quiet origin main
    local target deployed running
    target=$(resolve_version "${1:-}")
    # The checkout is the deployed commit: deploys move it, and nothing else should.
    deployed=$(git rev-parse HEAD)

    if ! images_exist "$target"; then
        if [ -z "${1:-}" ]; then
            fail "The images of the newest commit on main ($target) do not exist yet: its build is still running or its checks failed (Actions, workflow main)."
        fi
        fail "The images of $target do not exist: its checks failed, or it predates image builds. Or docker is not logged in to ghcr.io."
    fi

    if [ "$target" != "$deployed" ] &&
        git merge-base --is-ancestor "$target" "$deployed" &&
        ! git diff --quiet "$target" "$deployed" -- backend/alembic/versions/; then
        fail "Going back from $deployed to $target crosses a migration: fix forward; a migration rollback is done by hand, see infra/README.md"
    fi

    # Restarting a worker kills the job it runs. Queued jobs are safe: they wait in Redis.
    running=$(IMAGE_TAG="sha-$deployed" running_job_count)
    if [ "$running" -gt 0 ]; then
        fail "$running job(s) running; deploy when they finish (queued jobs are fine)."
    fi

    # Pulled before the checkout moves, so a failed pull leaves the server as it was.
    docker pull --quiet "$IMAGE_PREFIX/api:sha-$target"
    docker pull --quiet "$IMAGE_PREFIX/nginx:sha-$target"

    git checkout --quiet --detach "$target"
    export IMAGE_TAG="sha-$target"
    compose up -d --no-build --wait
    docker image prune -f
    # Our images stay tagged after the next deploy replaces them, so dangling-only pruning
    # never removes them. An older version is pulled again if it is ever deployed.
    docker image prune -a -f --filter "label=org.opencontainers.image.source=https://github.com/amitdvash/social-population-analysis"

    site_is_healthy || fail "Deployed $target, but $HEALTH_URL does not answer; see docker compose logs api"
    echo "Deployed $target ($(git log -1 --format=%s "$target"))"
}

# Inside a function, bash reads the whole script before running it, so the checkout above
# can replace this file while it runs.
main "$@"
