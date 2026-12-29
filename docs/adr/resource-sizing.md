# 0007: Sizing an installation from its machine (Issue #281)

Date: 29/12/2026 · Status: accepted, implemented for the cores and the memory (#281) · Revisit: when the first large machine is measured (#285, #135).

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
2. **What the owner agrees to:** the share of the machine the system may take: `small` (each part's minimum),
   `quarter`, `balanced` (half), `three-quarters` or `most` (all of it). From that share, 2 cores and 4 GiB are kept
   for the API and the database. Every share but `most` also pins all the containers to that many cores, so the
   choice is a real limit. Ollama does not see it by itself, so the planner also gives it a number of threads.
   The memory shown is an estimate: only the heavy workers and the local model have a memory limit.
3. **What each part can use:** one row per part, below.
4. **The division:** every part that is on gets its minimum first. What is left goes to the parts in the order of the
   rows, each up to its maximum. The rest stays free.
5. **The owner approves** the result, in the words of section 3.

"Per person" in the table counts the people whose analyses run at the same moment, not everyone with an account. The
system assumes 5.

| Part | Minimum | Maximum |
|---|---|---|
| Local model (Ollama) | The model's memory, one request at a time | One request per person. Each adds its own context memory |
| Heavy workers | 1 worker, 6 GiB | One per person, at least 8 cores each. Threads: the cores divided among them |
| Light workers | 2 workers, 512 MiB each | `MAX_ACTIVE_JOBS_PER_USER` (2) per person |

A GPU goes to the local model first and then to the heavy workers, if its memory holds both. The part has to
support it: the local model with #283, the emotion models with #284. Until then the planner only looks for
an NVIDIA GPU, and says that it is not used. #283 adds the check that Docker can pass it, and the assignment.

The planner also sets how many connections Postgres accepts, because every running job holds a few.

A new part, such as another analysis with its own worker, is one more row. The steps do not name any part.

With the local model and 5 people, before any extra requests at once for the local model:

| Machine | Today: light / heavy / threads | `most` | `balanced` |
|---|---|---|---|
| 8 cores, 15 GiB | 2 / 1 / 6 | 2 / 1 / 6, warns | not offered |
| 16 cores, 32 GiB | 16 / 2 / 7 | 10 / 2 / 7 | not offered |
| 64 cores, 256 GiB | 64 / 8 / 7 | 10 / 5 / 12 | 10 / 4 / 7 |
| 128 cores, 512 GiB | 128 / 16 / 7 | 10 / 5 / 25 | 10 / 5 / 12 |

A share that cannot hold the minimums, or that takes no less than a larger one, is not offered. `most` always is: when even the whole machine is short of
memory, as in the first row, it says so. The parts still run, because the limits seldom peak together.

The maximums are starting values. How many threads help one emotions run is not known: #285 measures it and adds a
ceiling.

### 3. What the owner sees

The person who installs may know nothing about cores or workers, so:

- **The system decides and the owner approves.** Enter always takes the recommendation.
- **A choice, never a number to invent.** Each option says when it fits and what people will notice: how many analyses
  run at the same time, how many cores each emotion analysis gets, and what stays free for other programs.
- **Three options, and "Another amount" for the rest.** Behind it are three quarters and a quarter, each with the same
  explanation, and only if it fits. One chosen before is on the main list at the next resize, so Enter keeps it.
- **One question.** The number of people is not asked, because most owners would guess. The summary states the
  assumption, and only an owner it does not fit changes it.
- **No internal words:** no workers, threads, queues or variable names. Exact values stay in `.env` for experts.

The question about the local model, just before it, gets the same treatment.

On a server with 64 cores and 256 GB, with the local model:

```text
How much of this computer may the system use?

  This computer has 64 processor cores, 256 GB of memory and no NVIDIA GPU.
  Your choice decides how many analyses can run at the same time. The others wait
  in line and start by themselves. It does not change the results of an analysis.
  An emotion analysis with more cores can finish sooner.
  Questionnaires on the local model take turns, so when several run at once, each is
  slower.

  1) Most of it   (recommended)
     Best when this computer is used only for this system.
     At the same time: up to 10 questionnaires and 5 emotion analyses.
     Each emotion analysis gets 12 cores.
     Uses up to 64 cores and about 46 GB of memory. No core is kept free.

  2) About half
     Best when other programs also run here.
     At the same time: up to 10 questionnaires and 4 emotion analyses.
     Each emotion analysis gets 7 cores.
     Uses up to 32 cores and about 40 GB of memory. The other 32 cores stay free.

  3) As little as possible
     Best for trying the system, or for one or two people.
     At the same time: up to 2 questionnaires and 1 emotion analysis.
     Each emotion analysis gets 6 cores.
     Uses up to 8 cores and about 18 GB of memory. The other 56 cores stay free.

  4) Another amount
     Shows what you get before you choose.

Press Enter for 1, or type 1, 2, 3 or 4:
```

After the choice:

```text
The system will use most of this computer.

Up to 10 questionnaires can run at once, enough for about 5 people running
analyses at the same moment. Any others wait in line.

  - It takes only what it can use, so about 210 GB of memory stay free.
  - When no analysis runs, the processor is almost idle.
  - You can change this at any time with: ./setup.sh resize

Press Enter to accept, b to go back, or p to let more analyses run at once:
```

`p` asks this, again without a free number, and leaves out a size that does not fit the share:

```text
How many people may be running analyses at the same moment?

  Count only people whose analyses are running, not everyone with an account or
  everyone looking at results. If more people start one, it waits in line.

  1) About 5: up to 10 questionnaires and 5 emotion analyses with 12 cores each, 46 GB of memory
  2) About 20: up to 40 questionnaires and 8 emotion analyses with 7 cores each, 79 GB of memory
  3) About 50: up to 100 questionnaires and 8 emotion analyses with 7 cores each, 109 GB of memory

Press Enter for 1, or type 1, 2 or 3:
```

In local mode the recommendation is "About half", because it is usually someone's own computer. When that is not
offered, Enter takes the smallest option, so nobody gives the system more than they meant to. If only one option
fits the machine, there is no question: the summary says what was chosen and why, and waits for Enter.

### 4. Changing it later

- `./setup.sh resize` runs the planner again, shows the old and new values side by side, and writes `.env` only after
  a yes. It keeps a copy of the old file. The new sizes apply at the next start, which stops running jobs, so it says
  so first.
- The share and the number of people are saved in `.env`, so the next resize starts from them.
- A normal update never changes a size. If the machine changed, it prints one line that suggests a resize.

### 5. Where the code lives

A script of its own, `infra/sizing.sh`, that `setup.sh` runs: it takes the machine, the share and the number of
people and prints the values, with no other effect, so tests can run it for any machine. The container's half is
`backend/src/shared/cpu.py`. In shell, because it runs before any image is
built, and a Mac or a server may not have Python.

## Rejected

- **Asking for the number of workers, cores or people:** a number without a basis is a guess, and it confuses.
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
