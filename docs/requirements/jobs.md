# Requirements: background jobs

Module: `backend/src/jobs/`. Issue #39. Builds on [`projects.md`](projects.md) (every
job belongs to a project; access only through `get_project_member`) and on
[ADR 0003](../adr/result-store-resume.md) (`ParquetResultStore`, which lets a run
continue without redoing finished batches).

Decisions already taken in `docs/team-guide.md` ("Background jobs") and not reopened
here: RQ on Redis, worker containers built from the `api` image, Redis persisted with
AOF, a `job_timeout` per job type, and a crashed job is marked interrupted and resumed by
the user, never automatically.

## Summary

**As a researcher**, I want a long analysis run to happen in the background, to see
its status and progress while it runs, to cancel it when I no longer need it, and to
continue it after a crash without paying again for the batches that already finished.

**As a module developer** (questionnaires, emotions, topics), I want one way to start a
job and report its progress, so my module only says what to do with the job's
parameters.

## Delivery

#39 builds the queue, the table and the status endpoint. Interruption detection and
resume (#67, sprint 4) need a job type that runs long enough to be interrupted; the
first one is the emotions run (#123). They are specified here so #39's design leaves
room for them; their columns come with #67's migration.

| Part | Issue |
|---|---|
| `redis`, the `light` and `heavy` queues and their workers, `clients/redis.py` | #39 |
| `jobs` table, enqueue, the task entry point, `queued → running → succeeded / failed` | #39 |
| `GET /api/projects/{project_id}/jobs/{job_id}` | #39 |
| `GET /api/projects/{project_id}/jobs`, with a `status` filter | #105 |
| `run_pipeline`'s per-batch hook (`on_batch_done`) | #67 |
| Passing `report_progress` to that hook | #13, in `run_analysis` |
| Heartbeat, `interrupted`, `POST .../resume` | #67 |
| `cancelled`, `POST .../cancel` | #104 |
| `stopped`, `POST .../stop` | #222 |
| Stopping by itself when a person must act, `GET .../resume-options`, a provider in `POST .../resume` | #241 |
| `GET .../results`, a finished run's results as CSV or Excel | #121 |
| `DELETE .../jobs/{job_id}`, a run with its results and history | #208 |

## User stories

### Running a job

**Given** I am a member of a project
**When** I start an analysis (through that module's own endpoint)
**Then** I get the job back with status `queued` immediately, and the request does not
wait for the work.

**Given** a job is `queued`
**When** a worker picks it up
**Then** its status becomes `running`, and `started_at` is set if this is its first start.

**Given** a job is `running`
**When** its handler returns
**Then** its status becomes `succeeded` and `finished_at` is set.

**Given** a job is `running`
**When** its handler raises, or the job exceeds its type's timeout
**Then** its status becomes `failed`, `finished_at` is set, and `error` holds a message I
can read. Internal details (stack trace, SQL, file paths) go only to the worker log.

**Given** I already have 2 jobs `queued` or `running`, in any project
**When** I start another analysis
**Then** I get `409` `active_job_limit_reached`, nothing is recorded, and I can start it
once one of my jobs finishes. Other members' jobs do not count toward my limit.

**Given** Redis is unreachable
**When** I start an analysis
**Then** I get `503`, and the job is recorded as `failed` with "The job queue is
unavailable", so it does not sit in `queued` forever.

**Given** a worker took my job, but failed before marking it `running` (Postgres was
unreachable at that moment)
**When** I look at the job
**Then** it is still `queued`, and shows no error: the reason is only in the worker's log. It
does not run by itself. I can cancel it at any time, or resume it once it has been `queued`
for an hour. Until then it counts toward its user's active-job limit.

### Watching a job

**Given** I am a member of the job's project, or an admin
**When** I open the job
**Then** I get its title, type, parameters, status, progress, error, who started it, and its
timestamps.

**Given** a job belongs to project A
**When** I open it under project B's path, even as a member of B or as an admin
**Then** I get `404`.

### Interruption and resume (#67)

**Given** a job is `running`
**When** its worker dies (container restart, deploy, out of memory, server reboot)
**Then** within 15 minutes the job is marked `interrupted`.

**Given** a job is `interrupted` or `failed`
**When** a project member resumes it
**Then** it goes back to `queued` with the same id and parameters, and when it runs,
batches that already have a result file are skipped (ADR 0003). Progress continues from
where it stopped: it never goes down, and it stays there while the skipped batches go by.

**Given** a job is `running` with a recent heartbeat, `succeeded`, or `queued` less than an
hour ago
**When** I try to resume it
**Then** I get `409`.

**Given** the member who started an `interrupted` or `failed` job already has 2 jobs
`queued` or `running`
**When** I resume that job, whether I started it or not
**Then** I get `409` `active_job_limit_reached`, the same as starting a new job.

### Attempt history (#236)

**Given** a job was stopped, interrupted or failed, and then resumed
**When** I open it
**Then** I see when it first started, how long it ran in total without the time it was
stopped or queued, and each start, end and resume with its time.

**Given** a resumed job has finished a new batch
**When** I open it
**Then** the time left is estimated from the current attempt's own batches only: the time since
its first new batch began, without the time spent skipping saved ones. Before it finishes that
batch there is no estimate.

### Cancelling a job (#104)

**Given** a job is `queued`
**When** a project member cancels it
**Then** its status becomes `cancelled` and `finished_at` is set, and it never runs.

**Given** a job is `running`
**When** a project member cancels it
**Then** its status becomes `cancelled` at once, and it no longer counts toward its
user's active-job limit. The worker finishes the batch it is on and stops before the
next one. Batches already finished stay on disk. A run with several batches in flight (#238)
does not wait for the others, and their results are not saved.

**Given** a job is `succeeded`, `failed`, `interrupted`, `cancelled` or `stopped`
**When** I try to cancel it
**Then** I get `409` `job_not_cancellable`.

**Given** a job is `cancelled`
**When** I try to resume it
**Then** I get `409` `job_not_resumable`.

### Stopping a job to resume it later (#222)

**Given** a job is `queued` or `running`
**When** a project member stops it
**Then** its status becomes `stopped` and `finished_at` is set, the same as a cancel, and it
no longer counts toward its user's active-job limit. Batches already finished stay on disk. The
worker starts no new batch, saves every batch it has in flight (#238) and counts it in the
progress, and exits.

**Given** a job is `stopped`, and its worker has saved the batches it was on and exited
**When** a project member resumes it
**Then** it is `queued` at its next attempt, and it continues from the last finished batch.

**Given** a job is `stopped`, but its worker is still finishing its batch
**When** I try to resume it
**Then** I get `409` `job_still_stopping`, and I can resume it once the batch is saved.

**Given** a job is `succeeded`, `failed`, `interrupted`, `cancelled` or `stopped`
**When** I try to stop it
**Then** I get `409` `job_not_stoppable`.

### Stopping on a used-up quota, and going on with another provider (#241)

**Given** a run uses an outside LLM provider
**When** the quota is used up, there is no credit, the key is rejected or was removed, or the
company that runs the model for the provider stays busy
**Then** no new request is sent, the answers to those already sent are saved, and the run becomes
`stopped` with the reason. Its worker takes another job, and the run can be resumed right away.

**Given** the quota ends with the answer for the run's last author
**When** that answer is saved
**Then** the run is `succeeded`, not `stopped`.

**Given** a run's model is offered by more than one provider
**When** a project member resumes the run
**Then** they choose the provider, the last one by default, and only the unfinished batches are
sent. The run uses their own account from there. Without a key for the chosen provider they are
sent to Settings.

**Given** a run started on one model
**When** I try to resume it on another
**Then** I get `409` `resume_model_not_allowed`: mixing models would make differences between
models look like differences between populations, so a different model needs a new run. A local
model has its own `model_id`, so its run resumes only on it.

### Downloading a run's results (#121)

**Given** an analysis run is `succeeded`
**When** a project member downloads its results as CSV or Excel
**Then** they get the run's stored rows, in their stored order, plus a `population` column
with each author's population, empty for an author without one.

**Given** the results are too large for an Excel workbook
**When** I download them as Excel
**Then** I get `422` and a message that tells me to download the CSV.

**Given** a job is in any other status
**When** I download its results
**Then** I get `409` `job_not_succeeded`.

### Deleting a run (#208)

**Given** a job is `succeeded`, `failed` or `cancelled`, and I started it, own the project or am
an admin
**When** I delete it
**Then** its result files, its attempts and its row are gone for good, and no other run changes.

**Given** a job is `queued`, `running`, `interrupted` or `stopped`
**When** I try to delete it
**Then** I get `409` `job_not_deletable`, and nothing is removed.

**Given** a job is `cancelled`, but its worker is still finishing its batch
**When** I try to delete it
**Then** I get `409` `job_still_stopping`, and I can delete it once the batch is saved.

**Given** deleting a job failed midway
**When** I delete it again
**Then** what was left of it is removed.

## Statuses and transitions

```mermaid
stateDiagram-v2
    [*] --> queued: enqueue
    queued --> running: worker picks it up
    queued --> failed: Redis unreachable on enqueue
    queued --> queued: worker fails before marking it running
    queued --> queued: resume, if queued over an hour ago
    running --> succeeded: handler returns
    running --> failed: handler raises, or job_timeout
    running --> interrupted: no heartbeat for 15 min
    queued --> cancelled: cancel
    running --> cancelled: cancel
    queued --> stopped: stop
    running --> stopped: stop, or a RunStoppingError
    interrupted --> queued: resume
    failed --> queued: resume
    stopped --> queued: resume
    succeeded --> [*]
    cancelled --> [*]
```

Every transition is one conditional `UPDATE ... WHERE id = :id AND status = :from AND
attempt = :attempt`. If it matches no row, the transition did not happen, and the caller
stops. This makes a duplicate delivery from Redis harmless: the second copy finds the job
already `running` and exits without doing anything.

Every transition also writes the attempt's row in `job_attempts`, in the same transaction and
only if the `UPDATE` matched, so an older worker cannot change the history either (#236):

| Transition | `job_attempts` |
|---|---|
| job created, or resumed | a new row, with `queued_at`, `requested_by` = who started or resumed it (#240), and `llm_provider` and `llm_model` = what it asks (#241) |
| `queued → running` | `started_at` |
| none: the first batch without a saved result begins | `first_batch_at`, and `batches_at_start` = the job's `progress_done` |
| `→ succeeded`, `failed`, `cancelled`, `stopped` | `outcome` = the status, `ended_at` = the job's `finished_at` |
| `running → interrupted` | `outcome`, and `ended_at` = the last `heartbeat_at`, not the time it was noticed |
| `queued → queued` (resume after an hour in the queue) | the old row: `outcome` = `interrupted`, `ended_at` = now, no `started_at`, since it never ran |

`attempt` starts at 1 and goes up by one on every resume. The worker gets the attempt
number with the job. A worker from an earlier attempt that is somehow still alive cannot
move the job to `succeeded` or `failed`, and stops before its next batch once its
heartbeat matches no row (below).

### What marks a job `interrupted` (#67)

- While a job runs, the worker writes `heartbeat_at = now()` every 30 seconds from a
  background thread with its own database session, with the same `attempt` condition, while
  the status is `running`, or `stopped` by a user (below). Moving the job to `running` writes the first one, so a
  worker that dies before its first beat is still caught.
- A `running` job whose `heartbeat_at` is older than 15 minutes is marked `interrupted`.
  The check is one `UPDATE` that runs before every read of a job (the status endpoint
  and, later, the job list), before a resume, at the start of every run (`run_job`), and
  in `enqueue` for the requesting user's jobs, under the user lock and before counting
  them against the limit. No scheduler process is needed: the status only matters when
  someone looks at it, and a run that starts picks up any crash before it. A dead job
  never blocks its user's limit.
- **Only one writer per run directory** (ADR 0003, decision 5). A worker that has not
  managed to write a heartbeat for 5 minutes, or whose heartbeat matched no row (a newer
  attempt exists), stops before its next batch: `report_progress` raises, and `run_job`
  exits without changing the job, which the stale check or the newer attempt now owns.
  This is why handlers must call `report_progress` after every batch: they pass it to
  `run_pipeline` as `on_batch_done`, which runs after every saved or skipped batch. By the time the
  15-minute mark lets someone resume, the old worker has stopped writing.
  `run_pipeline` saves only from the thread that calls it, so this also holds with several
  batches in flight: when `report_progress` raises because the worker may no longer write, those
  are abandoned and never saved.
- **This assumes one batch takes under 10 minutes.** A worker cannot stop in the middle
  of a batch. Job types with longer batches must use smaller ones.

### How a job is resumed (#67)

`POST .../resume` first runs the stale check, so a `running` job whose worker died is
resumable. The limit is checked for the user who started the job, since the job counts
toward them: resume takes the same lock as `enqueue` on that user's row and, for a job not
already `queued`, checks their active-job limit. Then one conditional
`UPDATE` accepts `interrupted`, `failed`, or `queued` with `queued_at` older than an hour,
sets `status = 'queued'`, adds 1 to `attempt`, clears `error` and `finished_at`, sets
`queued_at = now()`, and the job is enqueued again. `requested_by`, `started_at` and the
progress do not change. The handler opens `ParquetResultStore` on the same run
directory, `data/results/job_{id}/`, with the same `RunMetadata` built from the stored
parameters. The store accepts it as the same run and `run_pipeline` skips every batch
that has a part file. It still reports each skipped batch, counting from 1, because that call
also stops a worker that may no longer write; `record_progress` keeps the greater of the
stored and the reported number (#236). Once, before the first batch that is not saved, it calls
`report_progress` with `starts_new_batches`, which records where the attempt's own batches
begin. The stored progress may be below the number of saved batches (a batch is saved before
it is counted), so it alone cannot tell. If the parameters or the processor version changed in the
meantime, the store rejects the metadata, and the job fails with that reason instead of
mixing results from two configurations.

### What a run resumes with (#241)

A job type may set `resume_options` in `JOB_TYPES`: the import path of a function that lists, for
the user who asks, the providers a run may go on with. `jobs` knows nothing about models beyond
that list, and a type without it (emotions) resumes as above. Questionnaires list the offered
models with the run's `model_id`, taken from its `metadata.json`, so a model that left its
provider's list can still go on at another one.

- `GET .../resume-options` returns the list, and `POST .../resume` takes one of its entries.
  Without a body the run keeps what its last attempt used. Either way the choice is checked
  against the list before anything changes.
- The job's `params` never change: they are how the run started. Each attempt's `llm_provider`
  and `llm_model` say what it asked, and the handler gets them in `JobContext.llm`.

### How a run's parameters are shown (#314)

A job type may set `describe_params` in `JOB_TYPES`: the import path of a function that gets the job
and returns its own parameters in words, as labels and values in the order to show them.
`GET /jobs/{id}` returns them as `own_parameters`, and the lists do not. The parameters every
analysis takes (dataset, authors, dates, languages and sample seed) are not among them: the run page
words those itself, so they read the same for every analysis. A type without the function returns
null, and the page shows its stored `params`. The function reads `params` as they were stored and
must not fail on an old run, or on one whose questionnaire or provider is gone: the run must still
open.

### How a run stops by itself (#241)

An error that a person must act on is a `RunStoppingError` (`src/exceptions.py`). `run_pipeline`
starts no new batch, saves the ones in flight that still end well, and raises one error: any
other failure first, since that is the one to look at. `run_job` then moves the job to `stopped`
with the error and with no `heartbeat_at`, in one `UPDATE`, so it can be resumed at once. If a
user stopped the run meanwhile, their stop stays, without the error. The wait for the batches in
flight, which finish as usual with their retries, is limited by their own time limit of about 10
minutes (ADR 0005), and the run stays `running` until then.

### How a job is cancelled (#104)

`POST .../cancel` first runs the stale check, so a `running` job whose worker died is
`interrupted`, not cancelled. Then one conditional `UPDATE` accepts `queued` or `running`
and sets `status = 'cancelled'` and `finished_at = now()`. It has no `attempt` condition:
cancel targets the job, so a resume between the read and the update does not turn it into
a `409`, and the status alone stops a worker of any attempt. Nothing else changes: the RQ
queue is not touched.

- A cancelled `queued` job stays on its RQ queue. When a worker reaches it, moving it to
  `running` matches no row and the worker exits, the same as a duplicate delivery.
- A cancelled `running` job's worker stops at its next `report_progress`: storing the
  progress matches no row, so `report_progress` raises and `run_job` exits without a
  transition. It does not wait for the next heartbeat.

Stop (#222) is the same `UPDATE` with `status = 'stopped'`, but a stopped job can be
resumed, so the batches in flight are saved (#238). When storing the progress matches no
`running` row, the worker stores it on a row that is `stopped` at its own attempt. If that
matches, `report_progress` raises `JobStoppedError`, a `RunStoppingError`, and `run_pipeline`
saves and reports what is in flight before it raises. An author in flight finishes as usual,
with its retries, so the worker can take up to about 10 minutes to exit. If not, the job was cancelled or a newer
attempt owns it, and the batches in flight are abandoned. The job stays as the user left it.

Resume waits for the worker, to keep one writer per run directory (ADR 0003). The worker keeps
writing heartbeats to a job stopped at its attempt. Once the handler and the heartbeat thread
have ended, `run_job` clears
`heartbeat_at` of a job stopped or cancelled at its attempt, and resume accepts `stopped` only with no
heartbeat, or one older than 15 minutes (the worker died). Resume clears `heartbeat_at`,
so an old one never blocks a stop of the queued attempt.

### How a job is deleted (#208)

`DELETE .../jobs/{job_id}` locks the job's row (`SELECT ... FOR UPDATE`) and checks the
permission and the status under the lock. A `cancelled` job must also have no worker left, by
the same heartbeat condition as resuming a stopped one, or the batch being written would leave
files that belong to no job. Then, in this order:

1. Remove what an earlier delete that failed left in `data/results/job_{id}.deleting/`.
2. Rename `data/results/job_{id}/` to that name, in one step, so nothing ever reads a run with
   part of its results, and remove it with everything in it. A job that never wrote results has
   no directory.
3. Delete the job's rows in `job_attempts` and its row in `jobs`, and commit.

A failure at any point leaves the row, so deleting again continues from there. A resume or a
second delete that arrives meanwhile waits for the lock and then finds no job. A queue entry of
a deleted job does nothing, like that of a cancelled one. A results download in progress does
not hold the lock, so it breaks off.

## Queues

**A new job starts right away, and under load it runs slower instead of waiting behind
long runs.** An RQ worker runs one job from start to end, so with a single worker one
multi-day questionnaire run on a free-tier model would hold up every job behind it.

There are two queues, each with its own workers:

| Queue | For | Examples | Workers (development / server) |
|---|---|---|---|
| `light` | I/O-bound jobs: the work happens elsewhere and the worker mostly waits | LLM questionnaire | `LIGHT_WORKERS`: 2 / by the machine |
| `heavy` | CPU-bound jobs | emotion model, BERTopic | `HEAVY_WORKERS`: 1 / by the machine |

- **Routing:** the job type decides the queue. Each registry entry names its queue, and
  `enqueue` puts the job there. Nobody picks a queue per job.
- **How many of each:** `./setup.sh` decides it from the machine, the owner's choice and the need
  ([ADR 0007](../adr/resource-sizing.md)). A light job spends its time waiting for the provider, so
  its workers follow the number of people and not the cores. A heavy job uses every core it is
  given, so a second heavy worker needs 8 more cores.
- **The heavy worker cannot starve the API and the database:** it has a memory limit, and
  `OMP_NUM_THREADS` caps the threads its models use. It and
  `ollama`, the local LLM, also have a low CPU weight (`cpu_shares: 256` against the
  default 1024): when the CPU is busy the API, the database and nginx get it first, and
  when it is idle the models use every core the owner allowed (`CPU_SET`). A weight, not named
  cores, so it works on any machine.
- **Light workers never load ML libraries.** The registry holds each handler as an import
  path, and `run_job` imports it only when it runs that job, so the modules of a heavy
  job type are imported only by the heavy worker.
- **One user cannot fill a queue.** A user can have at most `MAX_ACTIVE_JOBS_PER_USER`
  (default 2) jobs `queued` or `running`, across all projects. Without it, eight long runs
  from one person would take every light worker, and everyone else's job would wait.
- The numbers are starting values, to be tuned after measuring with `docker stats`.

## Input and output

### Starting a job (for module developers)

There is no generic "create job" endpoint. Each analysis module has its own endpoint
under its project path, validates its own parameters, and calls:

```python
job = runner.enqueue(
    session, access, job_type="questionnaire", params=run_params, title=title
)
```

- `access` is the `ProjectAccess` from `get_project_member`; the job records its
  `project_id` and the requesting user.
- `params` is the module's Pydantic model, stored as JSON. It is everything the handler
  needs, so the job can run, and be resumed, from the row alone.
- `title` is how a researcher recognizes the run (#133). The calling module builds it, since
  `jobs` knows nothing about datasets or questionnaires: "<questionnaire title> · <dataset
  name>", or "Emotions · <dataset name>". It is a snapshot from the start, is not unique (the
  screens show the run number after it) and cannot be edited. It has at most 300 characters
  (`JOB_TITLE_MAX_LENGTH`), so a questionnaire definition's `title` has at most 197: the rest
  is left for " · " and the longest dataset name.
- `llm`, optional, is the provider and model the first attempt asks (#241).
- `job_type` must be in the registry in `jobs/constants.py`, which maps each type to its
  handler (an import path string, so `jobs` never imports an analysis module), its queue
  and its `job_timeout`. #39 shipped the registry empty; the emotions run (#123) added the first
  entry.
- A job type that belongs to a feature (`job_types` in `features/constants.py`, #196) is
  refused by `create_job` and `resume_job` while its feature is off (404 `feature_disabled`)
  or not ready (409 `feature_not_ready`, with the reason), and by `export_results` only
  while it is off, so its results stay readable while it waits for setup. `stop_job`,
  `cancel_job` and `delete_job` ignore the feature: they start no work and show no results, so
  a run can be stopped or deleted even after its feature was turned off.

A feature's setup step is a **system job**: `service.create_system_job(session, job_type)`
records it with no `project_id` and no `requested_by`, and `runner.enqueue_system_job` puts
it on its queue once committed. It is in no project's list and counts toward no user's
limit. Its handler gets a `SystemJobContext` (no project, no run directory) and otherwise
runs like any job: status, progress, heartbeat, interruption. A setup job queued for over
`RESUMABLE_QUEUED_AFTER` no longer counts as running: Run setup queues the same job again at
its next attempt, so its old queue entry does nothing if a worker still reaches it.

The worker always runs `jobs.tasks.run_job(job_id, attempt)`. It marks the job
`running`, imports the type's handler, calls it with the job's id, project, parameters,
run directory and a progress callback, then marks the job `succeeded`, `failed`, or `stopped`
for a `RunStoppingError`.
Handlers call the progress callback after every batch, by passing it to `run_pipeline`
as `on_batch_done`: it is also where a worker that may no longer write (see "What marks a
job `interrupted`") is stopped.

### Endpoints

| Method | Path | Who | Success |
|---|---|---|---|
| GET | `/api/projects/{project_id}/jobs` | member | `200` `Page[JobListItemOut]` |
| GET | `/api/projects/{project_id}/jobs/{job_id}` | member | `200` `JobDetailOut` |
| GET | `/api/projects/{project_id}/jobs/{job_id}/resume-options` | member (#241) | `200` `list[ResumeOptionOut]`, empty when there is nothing to choose |
| POST | `/api/projects/{project_id}/jobs/{job_id}/resume` | member (#67) | `200` `JobOut`. Optional body `{provider, model}` (#241) |
| POST | `/api/projects/{project_id}/jobs/{job_id}/cancel` | member (#104) | `200` `JobOut` |
| GET | `/api/projects/{project_id}/jobs/{job_id}/results?format=csv\|xlsx` | member (#121) | `200`, a file download |
| DELETE | `/api/projects/{project_id}/jobs/{job_id}` | who started it, or owner (#208) | `204` |

The list is the project's jobs only, newest first (`created_at`, then `id`, both
descending), paginated with `page` and `page_size` like the other lists. `status` is
optional and repeatable (`?status=queued&status=running`): only jobs in any of the given
statuses are returned, and `total` counts only those, so the menu can count active runs
with one request. An unknown status is `422`; no `status` means every status. The stale
check runs first, as for a single job.

`JobOut`: `id`, `project_id`, `type`, `title`, `params`, `status`, `progress`, `error`,
`requested_by` (`user_id`, `full_name`), `attempt`, `created_at`, `queued_at`, `started_at`,
`finished_at`. `started_at` is the first start; a resume does not change it.

- `title` is never null. A run from before #133 has none stored, so it is its type in words
  ("emotion_analysis" -> "Emotion analysis").
- `progress` is `{done, total}`. `done` counts finished batches, including ones skipped
  on resume. `total` is `null` until the handler knows it. An analysis run
  reports it from its first batch, AUTHOR-batched runs included (#221).
- `error` is `{code, message}` or `null`. For a domain error (`AppError`), these are its
  `code` and `message`. For anything else they are `internal_error` and "The job failed
  unexpectedly.", the same rule as the API's error handler. A `stopped` job has one only if it
  stopped by itself (#241).

`JobListItemOut`, the list's item, is `JobOut` plus `selection` (#252): the authors and posts an
analysis run recorded in its `metadata.json` that it reads, in all and per population
(`{authors, posts, populations: [{population, authors, posts}]}`). It is `null` until the run
starts, for a run from before #252, and for a job that is not an analysis run.

`JobDetailOut` is `JobOut` plus the history (#236). The list does not return it:

- `attempts`, oldest first: `attempt`, `queued_at`, `started_at`, `ended_at`, `outcome`,
  `provider_label` (the LLM provider the attempt asked, or `null`), `batches_at_start`, `processing_seconds` and `running_seconds`. A job from before #236 has no
  rows for the attempts before its latest one at the time.
- `batches_at_start` and `processing_seconds` are the batches done when the attempt began its
  first new batch, and the seconds since then, up to its end or to now. They are `null` before
  that batch and where unknown. The time left is `processing_seconds / (done -
  batches_at_start) * (total - done)`, and needs both and at least one new batch.
- `running_seconds`: the sum of the attempts' own, each from its start to its end. A running
  attempt counts up to now on the server's clock; one that never started counts 0.

It also has `can_delete` (#208): whether the current user may delete the job, by its status and
their role. The run page shows Delete run by it, so the rule is only on the server.

The UI polls this endpoint every few seconds while a job is `queued` or `running`.

### Results files (#121)

The same code exports every analysis module's results, whatever its columns. `population`
comes from the run's dataset, by `author_id`. It is always present, and empty for every row
if the dataset has no population column.

- **CSV** is streamed one batch file at a time, so a run of any size can be downloaded. It
  is UTF-8 without a byte order mark, so in Excel import it as UTF-8 rather than
  double-clicking it. Values are exactly as stored. A null is an empty field, and an empty text is
  `""`. A nested value is written as JSON, and a binary one as base64.
- **Excel** has a Results sheet and an About sheet: the analysis and its version, the job,
  the dataset, the parameters, the provenance, and a note that the scores are research
  estimates, not a diagnosis. Numbers and booleans are native cells, with up to 16
  significant digits. Everything else is text as in the CSV, and so are the values that an
  Excel number cannot hold: NaN, infinity, and integers beyond 2^53.
- **Excel limits:** 1,048,576 rows including the header and 32,767 characters in a cell
  (Excel's own), 2,000,000 cells, rows x columns, and 100,000,000 characters of text in the
  workbook (ours). The workbook is built completely before the first byte is sent, so its
  time and disk space grow with the cells and the text. Our limits bound that work: at both
  of them, one build took 28 s and 460 MB of temporary files on a laptop. They do not
  guarantee that a workbook is ready within nginx's 60 s timeout: that was not measured on
  the server. A build continues after the client disconnects, and concurrent builds slow
  each other down.

### Data model

```mermaid
erDiagram
    projects ||--o{ jobs : has
    users ||--o{ jobs : requested
    jobs ||--|{ job_attempts : has
    jobs {
        int id PK
        int project_id FK "projects.id"
        int requested_by FK "users.id"
        string type
        string title "nullable"
        jsonb params
        string status "queued | running | succeeded | failed | interrupted | cancelled | stopped"
        int attempt "starts at 1"
        int progress_done "default 0"
        int progress_total "nullable"
        string error_code "nullable"
        string error_message "nullable"
        datetime created_at
        datetime queued_at "on create and on every resume"
        datetime started_at "nullable, the first start"
        datetime finished_at "nullable"
        datetime heartbeat_at "nullable"
    }
    job_attempts {
        int job_id PK "jobs.id"
        int attempt PK
        int requested_by "users.id; nullable"
        string llm_provider "nullable"
        string llm_model "nullable"
        datetime queued_at
        datetime started_at "nullable"
        datetime ended_at "nullable"
        string outcome "nullable; succeeded | failed | interrupted | cancelled | stopped"
        int batches_at_start "nullable"
        datetime first_batch_at "nullable"
    }
```

- `status` has a check constraint, like `users.role`. `type` does not: a new job type
  needs no migration, and `enqueue` checks it against the registry.
- Index on `(project_id, created_at)` for the job list.
- `started_at` is the job's first start. The start of each attempt is in `job_attempts`.
- `finished_at` is when the job last ended, and is empty again after a resume. An
  `interrupted` job has none: its attempt's `ended_at` is the last heartbeat.
- `job_attempts` came with #236's migration, which filled one row per existing job from what
  the job still held: its latest attempt. For those jobs `started_at` is the start the job
  still held, not always the first.
- An attempt's `requested_by` tells the handler (`JobContext.requested_by`) whose API keys to
  use. It is null for a system job and for attempts from before #240, which use the job's
  `requested_by`.
- `llm_provider` and `llm_model` came with #241's migration, which filled them from the params of
  every questionnaire job. They are null for a job type without an LLM. The key is never stored.
- During a deploy, the previous version's worker can end a job after the migration without
  ending its attempt. The interruption check, which runs before every read and resume, copies
  the end from the job to any attempt left open that way.
- `queued_at` is when the job last became `queued`, so an old enqueue does not make a
  freshly resumed job resumable again. `heartbeat_at` is the running worker's last
  heartbeat. Both, and the `interrupted` status value, came with #67's migration;
  `cancelled` came with #104's.

## Parameters and validation

| Field | Rule |
|---|---|
| `job_type` | Must be in the registry; otherwise a programming error, not a user error. |
| `params` | Validated by the calling module before `enqueue`. |
| `job_timeout` | Per type, in the registry. Hours, never RQ's 3-minute default. |
| `MAX_ACTIVE_JOBS_PER_USER` | Jobs one user may have `queued` or `running` at once, across projects. Default 2, at least 1. |
| Heartbeat interval / stale after / stop after / resumable queued after | 30 s / 15 min / 5 min / 1 hour (#67), constants in `jobs/constants.py`. |

## Flow and failure handling

- **Per-user limit under concurrency:** `enqueue` locks the requesting user's row
  (`SELECT ... FOR NO KEY UPDATE`), counts their `queued` and `running` jobs, and inserts
  the new one in the same transaction. Without the lock, two requests at once could both
  count one job below the limit and both insert. The lock is per user, not per project,
  because the limit spans projects. It is `FOR NO KEY UPDATE`, not `FOR UPDATE`: inserting
  any row with a foreign key to the user (a job, a membership) takes `FOR KEY SHARE` on
  the user row, which `FOR UPDATE` blocks, and with the project lock held by another
  request the two can deadlock. Two enqueues by the same user still wait for each other.
- **Enqueue order:** insert the row as `queued` and commit, then put `run_job` on the
  queue. Committing first means a fast worker always finds the row. If the enqueue
  fails, the row is marked `failed` and the endpoint returns `503`. If the API process
  dies between the commit and the enqueue, the row stays `queued` with no queue entry.
  This is rare enough to leave to resume, which also accepts a job `queued` over an hour
  ago (by `queued_at`).
- **A worker that cannot load the app:** it fails at start, not at its first job. The worker
  containers import `src.jobs.tasks` before they start `rq worker`, so with settings that
  fail validation or a broken import there the container exits, its healthcheck never passes,
  and `infra/deploy.sh` reports it. Jobs stay on the queue until a worker that works takes
  them. The check does not cover the job types' handlers, which load only when a job runs: a
  broken import in one passes the deploy, and the job ends as `failed`.
  In development the source is mounted, so an edit made after the worker started can still
  break the import of `src.jobs.tasks`; that job ends as in the next entry.
- **A worker that fails before `mark_running`:** opening the session, the stale check or
  `mark_running` itself raises when Postgres is unreachable. The exception goes to RQ, which
  logs it and puts its own job in its failed registry. The row stays `queued`, with no
  error, and nothing runs it again until a member resumes it (decision 7).
- **Worker restart during a deploy:** `docker compose` sends SIGTERM and kills the
  worker 10 seconds later. RQ's warm shutdown cannot finish an hours-long job in that
  time, so the job becomes `interrupted` and the user resumes it. Nothing is lost:
  finished batches are on disk.
- **Database connections across fork:** RQ forks a child process for every job. The
  worker's parent process never opens a database connection before forking, or it
  disposes the engine first, so a child never shares a pooled connection with its
  parent.
- **Exceptions:** `tasks.py` is one of the two places allowed to catch `Exception`
  (`backend/AGENTS.md`). It logs the traceback, records the safe error, and does not
  re-raise. The `jobs` table is the source of truth, not RQ's failed-job registry.

## Non-functional requirements

- **Scale:** ~5 users, a few jobs at a time. More capacity is more workers on a queue,
  or, for example for the GPU machine, a worker service on a queue of its own.
- **Cost per status poll:** the stale check (one `UPDATE` over `running` jobs and one over
  open attempts, a handful at this scale), one lookup by `(project_id, id)` and one of the
  job's attempts, after the access check.
- **Redis:** AOF on a volume, so queued jobs survive a Redis restart. No port published
  in production; in development, bound to `127.0.0.1` for running the worker outside
  Docker.
- **Logging:** job enqueued, started, succeeded, failed (with traceback), stopped, interrupted,
  resumed, cancelled and deleted, each with the job id, project id, type and attempt. A cancel
  and a delete also log the id of the user who did it, since it may be another member's run.

## Error cases

| Case | Response |
|---|---|
| Not a member of the project, or not logged in | `403` / `401` (from `projects` and `accounts`) |
| Job id does not exist, or belongs to another project | `404` `job_not_found` |
| The user already has `MAX_ACTIVE_JOBS_PER_USER` jobs `queued` or `running` | `409` `active_job_limit_reached`, with the limit in `details`; nothing is recorded |
| Redis unreachable on enqueue | `503` `queue_unavailable`; the job is recorded as `failed` |
| Resume a job that is not `interrupted`, `failed`, or `queued` over an hour ago | `409` `job_not_resumable` (#67) |
| Resume with a model the run did not start with, or a provider not offered | `409` `resume_model_not_allowed` (#241) |
| Resume without a choice when the last provider no longer offers the model | `409` `resume_provider_gone` (#241) |
| Resume on a provider for which the user saved no key | `409` `llm_key_missing` (#241) |
| Resume on a provider whose saved key no longer decrypts | `409` `unreadable_llm_key` (#241) |
| Resume on a model that is not ready | `503` `llm_model_unavailable`, with the reason (#241) |
| Resume with a provider, for a job type that has none to choose | `422` `resume_choice_not_supported` (#241) |
| Cancel a job that is not `queued` or `running` | `409` `job_not_cancellable` (#104) |
| Resume while the user who started the job has `MAX_ACTIVE_JOBS_PER_USER` jobs `queued` or `running` | `409` `active_job_limit_reached` (#67) |
| Delete a job that is not `succeeded`, `failed` or `cancelled` | `409` `job_not_deletable` (#208) |
| Delete a cancelled job whose worker is still finishing its batch | `409` `job_still_stopping` (#208) |
| Delete another member's job as a plain member | `403` `job_delete_forbidden` (#208) |
| Delete a job that is already deleted | `404` `job_not_found` (#208) |
| Download the results of a job that is not `succeeded` | `409` `job_not_succeeded` (#121) |
| Download as Excel results that are over a limit | `422` `not_exportable_to_excel`, with the numbers in `details` (#121) |
| Handler raises a `RunStoppingError` | Not an HTTP error: the job becomes `stopped` with `error` (#241) |
| Handler raises anything else or times out | Not an HTTP error: the job becomes `failed` with `error` |

## Permissions

| Action | Not a member | Member | Owner | Admin |
|---|---|---|---|---|
| Start a job (through a module's endpoint) | no | yes | yes | yes |
| See a job's status | no | yes | yes | yes |
| Resume a job (#67) | no | yes | yes | yes |
| Cancel a job (#104) | no | yes | yes | yes |
| Download a run's results (#121) | no | yes | yes | yes |
| Delete a job (#208) | no | only one they started | yes | yes |

Any member can resume or cancel any job in the project, not only the one who started it:
members share the project's data and runs. Deleting is narrower, since it cannot be undone.

## Reproducibility

The row keeps the job's type, full parameters, who ran it and when. Each handler stores
its processor and prompt versions in `RunMetadata` and with its results (ADR 0003 and
`backend/AGENTS.md`). The parameters plus the dataset version reproduce the run's input.

## Out of scope

- The jobs screen (#106).
- Automatic resume, and automatic retry of a failed job. Retries of transient errors
  inside a batch belong to the pipeline (team guide, "שמירת תוצאות והתאוששות").
- Ingestion as a job: decided in `datasets-upload.md`, open question 1.
- How many batches a run has in flight (#238, ADR 0005), and a provider's rate limit, which all
  workers share through Redis in the LLM client (#240).

## Dependencies

#38 (`projects`, `get_project_member`), #47 (`ParquetResultStore`). New packages: `rq`,
`redis`; `fakeredis` for tests, so CI needs no Redis service. #121 adds `xlsxwriter`, and
`openpyxl` for tests.

## Decisions

1. **The interruption check runs on read and at the start of every run, not on a
   schedule.**
   A schedule needs its own process or RQ's scheduler, for a status that matters only
   when someone looks at it. A job that died unseen is marked the next time anyone
   opens it.
2. **A `failed` job can be resumed too, not only an `interrupted` one.** A run that
   stopped on an outage the retries did not outlast still has its finished batches. If
   the failure was a bug, resuming fails again at no extra cost.
3. **`attempt` fences old workers.** Without it, a worker that lost its connection but
   kept running could write results alongside the resumed one, against ADR 0003's
   single-writer rule.
4. **Cancel changes only the row (#104).** A queued job is not removed from its RQ queue:
   the `mark_running` fence still has to handle a worker that dequeues it at the moment
   it is cancelled, removing it would need a fixed RQ job id per attempt, and it would
   add a Redis failure path to cancel, for no difference users can see.
5. **A running job shows `cancelled` at once, with no `cancelling` status.** The user's
   limit frees immediately, and the worker stops within one batch. A worker cannot stop
   in the middle of a batch, so the batch it is on still finishes and stays on disk.
6. **The CSV does not escape values that look like formulas (#121).** Adding a character
   before a leading `=`, `+`, `-` or `@`, as OWASP suggests, would change research data and
   break joins on ids such as `@handle` or `-1`. The remaining risk is opening a CSV with
   untrusted text directly in a spreadsheet program. The Excel download is the safe way to
   do that: it never writes a formula.
7. **A `queued` job whose RQ job failed stays `queued` (#167).** It is not matched against
   RQ's failed registry and not retried. A bad deploy cannot cause it: a worker that
   cannot load the app never takes a job, and a broken handler ends the job as `failed`. So
   what is left is rare, and cancel and resume already recover it.
   Marking it `failed` from the worker needs the database that was just unreachable, and
   checking Redis on every status read would add a failure path to it. The cost: the user
   sees a `queued` job with no reason.
8. **Only a run that ended for good can be deleted (#208).** An `interrupted` or `stopped` run
   can still be resumed, so it is refused like an active one. To delete one, resume it and then
   cancel it.
9. **The files are deleted before the rows (#208).** The other order could leave files that no
   job points to and nobody can find or delete. This way a failure leaves a run that is still
   listed, without results, and can be deleted again. The cost: a `failed` run left that way can
   still be resumed instead, and then it starts again from the first batch, repeating its LLM
   calls, while its progress stays at the old number until it passes it.
