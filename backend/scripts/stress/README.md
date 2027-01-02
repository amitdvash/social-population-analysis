# Large-machine measurements, round 1

What cores, a GPU and several requests at once really give, measured before the application is
changed to use them. The numbers go to #285 (one emotions run on more cores), #283 (the local
model on a GPU, several requests at once) and #284 (the emotion models on a GPU).

It runs the application's own code without Docker, Postgres or Redis, on a machine where you have
no root, such as a Slurm cluster. **Every text is synthetic; never point it at lab data.**

## Prepare

Needs [uv](https://docs.astral.sh/uv/) and internet access. It downloads about 10 GB into a work
directory outside the repository, on a disk the compute nodes also see. The system needs glibc 2.28
or later (`ldd --version`), on the compute nodes too.

```bash
cd backend/scripts/stress
./prepare.sh <work dir>
```

On a cluster run it as a job, because the login node is not for heavy work. The compute nodes then
need internet access:

```bash
sbatch --cpus-per-task=4 --mem=16G --time=1:00:00 prepare.sh <work dir>
```

## Run

| Plan | Measures | Needs | Time, a guess until the smoke plan ran |
|---|---|---|---|
| `smoke` | That the installation works | 4 cores, 16 GB | 10 minutes |
| `smoke-gpu` | The same, with the GPU | 1 GPU, 6 cores, 24 GB | 10 minutes |
| `emotions` | One run on 7, 16, 32 and 64 threads, with 1, 2 and 4 batches at once | 64 cores, 48 GB | 2 to 3 hours |
| `llm-cpu` | The local model on 16, 32 and 64 threads, with 1, 2 and 4 requests at once | the same | 3 to 6 hours |
| `gpu` | Emotions on the GPU in groups of 8, 64 and 256 posts, with and without TF32; the local model with 1, 4, 8 and 16 requests at once | 1 GPU with 24 GB, 6 cores, 48 GB | 1 to 2 hours |

By hand: `./run.sh <plan> <work dir>`. As a Slurm job, with the partition and account options of
your cluster added:

```bash
sbatch --cpus-per-task=4 --mem=16G --time=1:00:00 run.sh smoke <work dir>
sbatch --gpus=<card>:1 --mem=24G --time=1:00:00 run.sh smoke-gpu <work dir>
sbatch --gpus=<card>:1 --mem=48G --time=8:00:00 run.sh gpu <work dir>
sbatch --exclusive --cpus-per-task=64 --mem=48G --time=8:00:00 run.sh emotions <work dir>
sbatch --exclusive --cpus-per-task=64 --mem=48G --time=8:00:00 run.sh llm-cpu <work dir>
```

- Name the card, with the names your cluster uses, or Slurm may give one that is too old or too
  small (see below).
- Some clusters choose the cores of a GPU job themselves. If yours does not, add
  `--cpus-per-task=6`.
- Slurm may count each core twice, when the processor runs two threads per core (`lscpu`). Ask for
  twice the cores then: `--cpus-per-task=128` for 64.
- If only some machines have 64 cores, choose them with `--constraint=<feature>`. `sinfo` with
  `--format="%c %m %G %f"` lists the cores, memory, cards and features.

Thread counts above the job's cores are skipped. `--exclusive` keeps other jobs off the machine, which
would slow the CPU numbers by an unknown amount. It takes the whole machine, so ask whoever runs the
cluster first, or leave it out and check the machine's load during the run (`scontrol show node`).
Three repeats that agree do not rule out a neighbor, because they run one after another. A plan that
was cut off, or that had a failure, goes on where it stopped when you start it again.

The GPU part needs a driver for CUDA 13, which onnxruntime 1.27 and later is built with, and a card
that CUDA 13 supports: Turing (RTX 20 series) or later, not Pascal (GTX 10 series, P100).

## Results

In the work directory: `results-<plan>.jsonl` with every measurement, and `summary-<plan>.md` with
the median of the repeats.

- `cores_used` far below the threads means that more threads no longer help.
- `max_score_difference` compares the GPU's scores with the CPU's. The limit is 1e-4
  (`docs/adr/emotions-module.md`, decision 8). `tf32=off` makes the GPU calculate in full 32-bit
  precision, which onnxruntime does not do by default on cards that have TF32.
- `invalid`, `timed_out` and `failed` count authors. `authors_per_minute` leaves out the last two.
