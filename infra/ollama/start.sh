#!/bin/sh
# Starts Ollama and downloads MODEL unless the volume already holds it. See infra/README.md.
set -eu

ollama serve &
server=$!
# The shell is the container's main process, so it has to pass a stop on to Ollama.
trap 'kill "$server"' TERM INT

until ollama list > /dev/null 2>&1; do
    kill -0 "$server" || exit 1
    sleep 1
done

if ollama show "$MODEL" > /dev/null 2>&1; then
    echo "kept        $MODEL"
else
    # deploy.sh fails as soon as this container exits, so a short network error is retried
    # here. Not forever: a wrong model name has to fail the deploy.
    attempt=1
    until ollama pull "$MODEL"; do
        kill -0 "$server" || exit 1
        [ "$attempt" -lt 10 ] || exit 1
        attempt=$((attempt + 1))
        echo "retrying    $MODEL (attempt $attempt of 10)"
        sleep 15
    done
    echo "downloaded  $MODEL"
fi

wait "$server"
