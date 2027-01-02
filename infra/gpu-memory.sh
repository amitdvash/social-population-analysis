#!/usr/bin/env bash
# Prints the total and the free memory, in MiB, of every NVIDIA GPU that Docker can pass to a
# container, such as "24564, 24100". Fails with the reason when it can pass none.
set -euo pipefail

cd "$(dirname "$0")/.."

if ! nvidia-smi -L >/dev/null 2>&1; then
    echo "no NVIDIA GPU was found" >&2
    exit 1
fi
# The Redis image, because the system needs it anyway: Docker adds nvidia-smi to any image.
image=$(sed -n 's/^ *image: *\(redis:.*\)$/\1/p' docker-compose.yml)
if ! output=$(docker run --rm --gpus all --entrypoint nvidia-smi "$image" \
    --query-gpu=memory.total,memory.free --format=csv,noheader,nounits 2>&1 </dev/null); then
    # Docker ends its error with an empty line and a hint about --help.
    printf '%s\n' "$output" | sed "/^ *$/d; /^Run 'docker/d" | tail -n 1 >&2
    exit 1
fi
# The output also has the download of the image, the first time.
printf '%s\n' "$output" | grep -E '^ *([0-9]+|\[.*\]), *([0-9]+|\[.*\]) *$'
