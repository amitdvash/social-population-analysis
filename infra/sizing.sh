#!/usr/bin/env bash
# Divides one machine among the parts of the system (docs/adr/resource-sizing.md). It only
# prints values, as NAME=value lines, so it can run for any machine:
#
#     bash infra/sizing.sh <cores> <memory GiB> <local model GiB, or 0> <share> <people> \
#         <GPU GiB, or 0> <number of local models>
#
# share: most (all of the machine), three-quarters, balanced (half), quarter or small (the
# minimum of every part).
# people: how many people's analyses may run at the same moment.
# GPU: the free memory of the NVIDIA GPU that has the most, of those Docker can pass to a
# container.
#
# Besides settings of .env it prints what setup.sh shows the owner: USED_CORES, USED_GIB (the
# sum of the memory limits), USED_GPU_GIB and FITS (no when the share is too small to run
# every part).
#
# Written for bash 3.2 too (macOS).
set -euo pipefail

cores=$1 memory_gib=$2 local_model_gib=$3 share=$4 people=$5 gpu_gib=$6 local_models=$7

# The API, Postgres and Redis.
BASE_GIB=4
BASE_CORES=2
# What one heavy worker needs for the emotion models and DuckDB (docs/adr/emotions-module.md),
# and the cores it needs before a second one is worth more than a faster first one.
HEAVY_GIB=6
HEAVY_CORES=8
# Below this the site and an analysis would slow each other down.
MIN_SHARE_CORES=4
# A light worker mostly waits for the language model, but is a Python process with the app
# loaded, plus the process its job forks.
LIGHT_PER_GIB=2
MIN_LIGHT=2
# MAX_ACTIVE_JOBS_PER_USER in backend/src/config.py.
JOBS_PER_PERSON=2
# What the driver and the screen take of a GPU.
GPU_RESERVE_GIB=1
# The memory limit of the local model holds the weights and the context of one request. Each
# further one adds a context: 1 GiB for the 7 GiB of llama3.1:8b, and more for a larger model.
MODEL_GIB_PER_CONTEXT_GIB=7
# With too many at once, each reply gets so slow that it reaches the timeout in
# backend/src/clients/llm/ollama.py. A starting value, not measured yet (#283).
MAX_GPU_REQUESTS=16
# Postgres connections: the pools of the two API processes, and for each job its own, its
# heartbeat's and one that reads the user's API key. 100 is the default of Postgres.
BASE_CONNECTIONS=40
CONNECTIONS_PER_JOB=3
MIN_CONNECTIONS=100

max() { echo $(($1 > $2 ? $1 : $2)); }
min() { echo $(($1 < $2 ? $1 : $2)); }

minimum_gib=$((BASE_GIB + local_model_gib + HEAVY_GIB + MIN_LIGHT / LIGHT_PER_GIB))
case "$share" in
    most) share_cores=$cores share_gib=$memory_gib ;;
    three-quarters) share_cores=$((cores * 3 / 4)) share_gib=$((memory_gib * 3 / 4)) ;;
    balanced) share_cores=$((cores / 2)) share_gib=$((memory_gib / 2)) ;;
    quarter) share_cores=$((cores / 4)) share_gib=$((memory_gib / 4)) ;;
    small)
        # What one heavy worker needs, but never more than balanced takes.
        share_cores=$(min "$cores" "$(max "$MIN_SHARE_CORES" "$(min "$HEAVY_CORES" $((cores / 2)))")")
        share_gib=$(min "$memory_gib" "$minimum_gib")
        ;;
    *)
        echo "unknown share: $share" >&2
        exit 1
        ;;
esac

# Every part gets its minimum, also when the share is too small for all of them: the limits
# seldom peak together. FITS says so.
heavy_gib=$HEAVY_GIB
[ "$share_gib" -ge $((BASE_GIB + HEAVY_GIB)) ] || heavy_gib=$(max 2 $((share_gib - BASE_GIB)))

left_gib=$((share_gib - BASE_GIB - local_model_gib - MIN_LIGHT / LIGHT_PER_GIB))
heavy=$(min $((left_gib / HEAVY_GIB)) $((share_cores / HEAVY_CORES)))
heavy=$(max 1 "$(min "$heavy" "$people")")
left_gib=$((left_gib - heavy * heavy_gib + MIN_LIGHT / LIGHT_PER_GIB))
light=$(max "$MIN_LIGHT" "$(min $((left_gib * LIGHT_PER_GIB)) $((people * JOBS_PER_PERSON)))")
threads=$(max 1 $(((share_cores - BASE_CORES) / heavy)))

fits=yes
[ "$share_gib" -ge "$minimum_gib" ] || fits=no
case "$share" in
    three-quarters | balanced | quarter) [ "$share_cores" -ge "$MIN_SHARE_CORES" ] || fits=no ;;
esac
# Which cores the containers may use; empty for all of them.
cpu_set=
# Ollama counts the cores of the whole host, also in a container pinned to a few, and is then
# many times slower (ollama/ollama#17916). 0 lets it choose.
ollama_threads=0
if [ "$share_cores" -lt "$cores" ]; then
    cpu_set=0-$((share_cores - 1))
    ollama_threads=$(max 1 $((share_cores - BASE_CORES)))
fi

# Without a GPU the local model answers one request at a time: two at once on 4 cores were no
# faster together, and each took twice as long (#283). A GPU has to hold the whole model, because
# one that is partly on the processor is slow.
ollama_gpu=no parallel=1 used_gpu_gib=0
usable_gpu_gib=$((gpu_gib - GPU_RESERVE_GIB))
if [ "$local_model_gib" -gt 0 ] && [ "$usable_gpu_gib" -ge "$local_model_gib" ]; then
    ollama_gpu=yes
    case "$share" in
        most) share_gpu_gib=$usable_gpu_gib ;;
        three-quarters) share_gpu_gib=$((gpu_gib * 3 / 4)) ;;
        balanced) share_gpu_gib=$((gpu_gib / 2)) ;;
        quarter) share_gpu_gib=$((gpu_gib / 4)) ;;
        small) share_gpu_gib=$local_model_gib ;;
    esac
    share_gpu_gib=$(min "$share_gpu_gib" "$usable_gpu_gib")
    context_gib=$(((local_model_gib + MODEL_GIB_PER_CONTEXT_GIB - 1) / MODEL_GIB_PER_CONTEXT_GIB))
    parallel=$((1 + (share_gpu_gib - local_model_gib) / context_gib))
    parallel=$(max 1 "$(min "$parallel" "$(min "$people" "$MAX_GPU_REQUESTS")")")
    # Several may not fit in the GPU together, so the app sends one request at a time
    # (_requests_at_once in backend/src/clients/llm/ollama.py).
    [ "$local_models" -le 1 ] || parallel=1
    used_gpu_gib=$((local_model_gib + (parallel - 1) * context_gib))
fi

echo "LIGHT_WORKERS=$light"
echo "HEAVY_WORKERS=$heavy"
echo "HEAVY_WORKER_MEM_LIMIT=${heavy_gib}g"
echo "OMP_NUM_THREADS=$threads"
echo "OLLAMA_NUM_THREADS=$ollama_threads"
echo "OLLAMA_GPU=$ollama_gpu"
echo "OLLAMA_NUM_PARALLEL=$parallel"
echo "CPU_SET=$cpu_set"
echo "POSTGRES_MAX_CONNECTIONS=$(max "$MIN_CONNECTIONS" $((BASE_CONNECTIONS + (light + heavy) * CONNECTIONS_PER_JOB)))"
echo "USED_CORES=$share_cores"
echo "USED_GIB=$((BASE_GIB + local_model_gib + heavy * heavy_gib + (light + 1) / LIGHT_PER_GIB))"
echo "USED_GPU_GIB=$used_gpu_gib"
echo "FITS=$fits"
