#!/bin/sh
# Starts Ollama and downloads the models of LLM_MODELS (docker-compose.prod.yml) whose provider
# is ollama, unless the volume already holds them. See infra/README.md.
set -eu

# Left over from before a restart.
rm -f /tmp/models-ready

ollama serve &
server=$!
# The shell is the container's main process, so it has to pass a stop on to Ollama.
trap 'kill "$server"' TERM INT

until ollama list > /dev/null 2>&1; do
    kill -0 "$server" || exit 1
    sleep 1
done

# The image has no JSON tool: one object per line, then the model's name.
models=$(printf '%s' "$LLM_MODELS" | tr '{' '\n' | grep '"provider" *: *"ollama"' \
    | sed -n 's/.*"model" *: *"\([^"]*\)".*/\1/p')
[ -n "$models" ] || { echo "LLM_MODELS names no ollama model" >&2; exit 1; }

for model in $models; do
    if ollama show "$model" > /dev/null 2>&1; then
        echo "kept        $model"
        continue
    fi
    # deploy.sh fails as soon as this container exits, so a short network error is retried
    # here. Not forever: a wrong model name has to fail the deploy.
    attempt=1
    until ollama pull "$model"; do
        kill -0 "$server" || exit 1
        [ "$attempt" -lt 10 ] || exit 1
        attempt=$((attempt + 1))
        echo "retrying    $model (attempt $attempt of 10)"
        sleep 15
    done
    echo "downloaded  $model"
done
touch /tmp/models-ready

wait "$server"
