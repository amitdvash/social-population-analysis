# 0007: Sizing an installation from its machine (Issue #281)

Date: 29/12/2026 · Status: proposed · Revisit: when the first large machine is measured (#285, #135).

## Context

The system is installed on machines we do not know, from a laptop to a large GPU server. It should use what the
machine has, as far as the owner agrees and as far as the system can benefit.

Today `setup.sh` computes four values once, at the first install:

- It does not look for a GPU, and no container gets one.
- It takes everything but a 4 GiB reserve, and does not ask how much it may take.
- Light workers grow with the cores and not with the need: 64 on a machine with 64 cores.
- When the machine grows, the owner edits `.env` by hand.

## Decision

### 1. Two halves, each with one job

- **The planner** divides one machine among the containers: how many of each, and how much each may take. It runs
  on the host, from `setup.sh`, and writes `.env`. Only a Docker Compose installation needs it. On Kubernetes or
  a cluster job, the operator or the scheduler does this part.
- **The container** fits itself to what it was given. A value that is not set, such as the inference threads, comes
  from the container's own CPU limit and visible GPU, never from the size of the host.

The second half is what makes the same image fit Compose, Kubernetes and a cluster job. An explicit value in the
environment always wins.

### 2. The planner's steps

1. **What there is:** the cores and memory Docker can use, and the GPUs, with their memory, that Docker can pass to
   a container. A GPU that Docker cannot pass is reported with what is missing, and is not counted.
2. **What the owner agrees to:** two questions.
   - How much of the machine the system may take: `small` (each part's minimum), `balanced` (half) or `most`
     (all of it). From that share, 2 cores and 4 GiB are kept for the API and the database. The default is `most`
     on a server and `balanced` in local mode, which is usually someone's own computer.
   - How many people will run analyses at the same time. The default is 5.
3. **What each part can use:** one row per part, below.
4. **The division:** every part that is on gets its minimum first. What is left goes to the parts in the order of the
   rows, each up to its maximum. The rest stays free.
5. **The owner sees the result** and accepts or edits it, as today. If the minimums do not fit, it warns.

| Part | Minimum | Maximum |
|---|---|---|
| Local model (Ollama) | The model's memory, one request at a time | One request per person. Each adds its own context memory |
| Heavy workers | 1 worker, 6 GiB | One per person, at least 8 cores each. Threads: the cores divided among them |
| Light workers | 2 workers, 512 MiB each | `MAX_ACTIVE_JOBS_PER_USER` (2) per person |

A GPU goes to the local model first and then to the heavy workers, if its memory holds both. The part has to
support it: the local model with #283, the emotion models with #284. Until then the planner says that the GPU is
not used.

A new part, such as another analysis with its own worker, is one more row. The steps do not name any part.

With the local model and 5 people, before any extra requests at once for the local model:

| Machine | Today: light / heavy / threads | `most` | `balanced` |
|---|---|---|---|
| 8 cores, 15 GiB | 2 / 1 / 6 | 2 / 1 / 6, warns | 2 / 1 / 2, warns |
| 16 cores, 32 GiB | 16 / 2 / 7 | 10 / 2 / 7 | 2 / 1 / 6, warns |
| 64 cores, 256 GiB | 64 / 8 / 7 | 10 / 5 / 12 | 10 / 4 / 7 |
| 128 cores, 512 GiB | 128 / 16 / 7 | 10 / 5 / 25 | 10 / 5 / 12 |

"Warns" means that the minimums need more memory than the share. They still run, because the limits seldom peak
together, but the owner should know.

The maximums are starting values. How many threads help one emotions run is not known: #285 measures it and adds a
ceiling.

### 3. Changing it later

- `./setup.sh resize` runs the planner again, shows the old and new values side by side, and writes `.env` only after
  a yes. It keeps a copy of the old file. The new sizes apply at the next start, which stops running jobs, so it says
  so first.
- The owner's two answers are saved in `.env`, so the next resize offers them as the defaults.
- A normal update never changes a size. If the machine changed, it prints one line that suggests a resize.

### 4. Where the code lives

A file of its own, `infra/sizing.sh`, that `setup.sh` loads: it takes the machine and the two answers and prints the
values, with no other effect, so tests can run it for any machine. In shell, because it runs before any image is
built, and a Mac or a server may not have Python.

## Rejected

- **Sizing again at every start:** a restart would change how the system behaves without anyone asking.
- **No limits, letting the parts compete:** one emotions run could take the memory that the database needs.
- **The planner in the API or the admin screen:** changing containers needs control of Docker, which is root on the
  host (#200). The admin screen can show the values.
- **Kubernetes manifests now:** nobody has asked for them, and we could not maintain them untested. #286 lists what
  prevents more than one instance, and what is worth fixing anyway.

## Consequences

- A machine larger than the need stays partly idle, on purpose. More people, or a larger share, uses more of it.
- One run gets faster only with #283, #284 and #285. This decision gives the resources; those use them.
- `OMP_NUM_THREADS` stays, as the planner's value for the heavy workers.
- `docs/team-guide.md` no longer says to design for one machine without a GPU: 8 cores and 16 GB is the smallest
  full installation, and not the target.
