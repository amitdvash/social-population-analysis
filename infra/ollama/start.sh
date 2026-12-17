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
    ollama pull "$MODEL"
    echo "downloaded  $MODEL"
fi

wait "$server"
