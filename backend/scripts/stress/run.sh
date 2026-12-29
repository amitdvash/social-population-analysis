#!/bin/bash
# Runs one plan of round1.py, by hand or as a Slurm job (README.md).
#
# Usage, from this folder: run.sh <plan> <work dir>
#                          sbatch <resources> run.sh <plan> <work dir>
set -euo pipefail

# Slurm runs a copy of this file from elsewhere, but starts it in the folder of the sbatch.
[ -f round1.py ] || { echo "Run this from backend/scripts/stress" >&2; exit 1; }
set -a
# shellcheck source=settings.env
. ./settings.env
set +a
case "$1" in
    *gpu) venv="venv-gpu" ;;
    *) venv="venv-cpu" ;;
esac
# What the numbers were measured on.
lscpu | grep -E '^(Model name|Socket|Core|Thread|CPU\(s\))'
free -g | sed -n 2p
if command -v nvidia-smi > /dev/null; then
    # It fails on a machine that has the program and no GPU.
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv || true
fi
exec "$2/$venv/bin/python" round1.py "$1" --work-dir "$2"
