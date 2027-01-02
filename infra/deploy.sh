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
if ! grep -Eq '^API_KEYS_SECRET=.' .env; then
    echo "API_KEYS_SECRET is missing from .env. Add a generated one by running this once, in $PWD:" >&2
    cat >&2 <<'EOF'

    printf '\nAPI_KEYS_SECRET=%s\n' "$(openssl rand -hex 48)" >> .env

It encrypts the users' LLM API keys, so never change it later; see infra/README.md
EOF
    exit 1
fi
# The server's own settings (infra/README.md, "Server settings"). docker compose stops on a
# missing one too, but it cannot tell which TLS_CERT_MODE needs which.
require_setting() {
    for name in "$@"; do
        if ! grep -Eq "^$name=." .env; then
            echo "$name is missing from .env; see Server settings in infra/README.md" >&2
            exit 1
        fi
    done
}
require_setting SITE_DOMAIN TLS_CERT_MODE LIGHT_WORKERS HEAVY_WORKERS HEAVY_WORKER_MEM_LIMIT \
    OMP_NUM_THREADS LLM_MODELS OLLAMA_MEM_LIMIT
# The certbot service runs only in letsencrypt mode (its compose profile).
profile=()
case "$(sed -n 's/^TLS_CERT_MODE=//p' .env | tail -n 1 | tr -d "\"'")" in
    letsencrypt)
        require_setting LETSENCRYPT_EMAIL
        # nginx would read the certificate from there instead of certbot's /etc/letsencrypt.
        if grep -Eq '^TLS_CERT_DIR=.' .env; then
            echo "TLS_CERT_DIR is for TLS_CERT_MODE=own; remove it from .env" >&2
            exit 1
        fi
        profile=(--profile letsencrypt)
        ;;
    own) require_setting TLS_CERT_DIR TLS_CERT_FILE TLS_KEY_FILE ;;
    *)
        echo "TLS_CERT_MODE in .env must be letsencrypt or own; see Server settings in infra/README.md" >&2
        exit 1
        ;;
esac

files=(-f docker-compose.yml -f docker-compose.prod.yml)
# The ollama service runs only when the server's models include a local one (its compose
# profile), the same test infra/ollama/start.sh uses.
if grep -E '^LLM_MODELS=' .env | tail -n 1 | grep -Eq '"provider" *: *"ollama"'; then
    profile+=(--profile ollama)
    if [ "$(sed -n 's/^OLLAMA_GPU=//p' .env | tail -n 1 | tr -d "\"'")" = yes ]; then
        # Before anything is replaced: Docker refuses to start a container without its GPU.
        if ! infra/gpu-memory.sh >/dev/null; then
            echo "OLLAMA_GPU=yes in .env, and Docker cannot use an NVIDIA GPU (reason above). Fix it, or run: ./setup.sh resize" >&2
            exit 1
        fi
        files+=(-f docker-compose.gpu.yml)
    fi
fi

# ./setup.sh chooses the code before it runs this (SKIP_GIT_PULL=1). A checkout that tracks no branch
# (a tag, on purpose) has nothing to pull.
if [ -n "${SKIP_GIT_PULL:-}" ]; then
    :
elif git rev-parse --abbrev-ref --symbolic-full-name '@{u}' >/dev/null 2>&1; then
    git pull
else
    echo "This checkout tracks no branch, so git pull is skipped and the checked-out code is deployed."
fi
APP_VERSION=$(./infra/app-version.sh)
export APP_VERSION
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
if ! docker compose "${files[@]}" "${profile[@]}" up -d --build --wait; then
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
