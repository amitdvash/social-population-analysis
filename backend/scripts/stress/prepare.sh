#!/bin/bash
# Fills the work directory with everything round1.py needs, so the measurements themselves use
# no network. Needs uv and internet access, not root. Run it again after a failure: it keeps
# what is complete.
#
# Usage, from this folder: prepare.sh <work dir>
#                          sbatch <resources> prepare.sh <work dir>
set -euo pipefail

# Slurm runs a copy of this file from elsewhere, but starts it in the folder of the sbatch.
[ -f round1.py ] || { echo "Run this from backend/scripts/stress" >&2; exit 1; }
WORK_DIR=$(mkdir -p "$1" && cd "$1" && pwd)
BACKEND=$(cd ../.. && pwd)
# The version of docker-compose.yml, so the numbers fit what an installation runs.
OLLAMA_VERSION=$(sed -n 's/.*image: ollama\/ollama://p' "$BACKEND/../docker-compose.yml")
MODEL=llama3.1:8b

cd "$BACKEND"
requirements=$WORK_DIR/requirements.txt
uv export --quiet --frozen --no-dev --no-emit-project --no-hashes --output-file "$requirements"
onnxruntime=$(sed -n 's/^onnxruntime==\([^ ;]*\).*/\1/p' "$requirements")

echo "== Python environments"
uv venv --quiet --allow-existing --python 3.12 "$WORK_DIR/venv-cpu"
uv pip install --quiet --python "$WORK_DIR/venv-cpu" --requirement "$requirements"
# onnxruntime-gpu replaces onnxruntime, and brings CUDA and cuDNN with it.
grep -v '^onnxruntime==' "$requirements" > "$WORK_DIR/requirements-gpu.txt"
uv venv --quiet --allow-existing --python 3.12 "$WORK_DIR/venv-gpu"
uv pip install --quiet --python "$WORK_DIR/venv-gpu" \
    --requirement "$WORK_DIR/requirements-gpu.txt" "onnxruntime-gpu[cuda,cudnn]==$onnxruntime"

echo "== Emotion models"
set -a
# shellcheck source=settings.env
. "$BACKEND/scripts/stress/settings.env"
set +a
PYTHONPATH=$BACKEND "$WORK_DIR/venv-cpu/bin/python" - "$WORK_DIR/models" <<'PYTHON'
import sys
from datetime import timedelta
from pathlib import Path

from src.emotions.model_download import download_models

download_models(Path(sys.argv[1]), lambda done, total: print(f"{done} MB of {total}"), timedelta(0))
PYTHON

echo "== Ollama $OLLAMA_VERSION"
if [ ! -f "$WORK_DIR/ollama/$OLLAMA_VERSION" ]; then
    rm -rf "$WORK_DIR/ollama"
    mkdir "$WORK_DIR/ollama"
    archive=$WORK_DIR/ollama.tar.zst
    curl --fail --location --silent --show-error --output "$archive" \
        "https://github.com/ollama/ollama/releases/download/v$OLLAMA_VERSION/ollama-linux-amd64.tar.zst"
    # Python and not tar, which needs a zstd program that a cluster may not have.
    uv run --quiet --no-project --with zstandard python - "$archive" "$WORK_DIR/ollama" <<'PYTHON'
import sys
import tarfile

import zstandard

with open(sys.argv[1], "rb") as file, zstandard.open(file, "rb") as data:
    with tarfile.open(fileobj=data, mode="r|") as archive:
        archive.extractall(sys.argv[2], filter="tar")
PYTHON
    rm "$archive"
    touch "$WORK_DIR/ollama/$OLLAMA_VERSION"
fi

echo "== $MODEL"
export OLLAMA_MODELS=$WORK_DIR/ollama-models
OLLAMA_HOST=127.0.0.1:$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
export OLLAMA_HOST
"$WORK_DIR/ollama/bin/ollama" serve 2> "$WORK_DIR/ollama-serve.log" &
trap 'kill $!' EXIT
until "$WORK_DIR/ollama/bin/ollama" list > /dev/null 2>&1; do
    kill -0 $! || { cat "$WORK_DIR/ollama-serve.log" >&2; exit 1; }
    sleep 1
done
"$WORK_DIR/ollama/bin/ollama" pull "$MODEL"
echo "Ready: $WORK_DIR"
