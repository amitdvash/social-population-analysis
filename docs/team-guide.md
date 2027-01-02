# Team guide

How the platform is built, the product decisions behind it, and how the team works.
A change here goes through a pull request, like code.

- Rules for writing code: [`AGENTS.md`](../AGENTS.md) and the `AGENTS.md` of each side.
- What each feature does: [`requirements/`](requirements/). Why it is built that way: [`adr/`](adr/).
- Terms: [`glossary.md`](glossary.md). The original plan, history only: [`archive/original-plan.md`](archive/original-plan.md).

## Overview

A website for a Ben-Gurion University lab that compares populations of social-media authors.
It runs on the university's server.

- **Psychological questionnaires with an LLM** (Noa's first priority): scores authors on a
  questionnaire, from their posts.
- **Datasets and basic charts:** upload a CSV; counts and distributions over time.
- **Emotions and sentiment:** a score between 0 and 1 for each emotion and for each of three
  sentiment classes, and polarity (positive minus negative) between -1 and 1.
- **Topic modeling (BERTopic):** on hold. The site has only a mock.
- **Platform:** users, an admin who sees everything, shared projects, background jobs.

The platform is always on. Questionnaires, emotions, topic modeling and password reset by
email are optional features that an admin turns on and off in Admin › Features. The rules
for a feature that is off are in [ADR 0005](adr/analysis-module-contract.md), decision 9.

### Cross-cutting requirements

- **Large data:** a typical X (Twitter) dataset has a few thousand authors and a few million
  posts. Never load all of it into memory.
- **Load:** about 5 researchers in practice, but the system should hold 100 users at once.
  Heavy work waits in a queue and runs as capacity allows.
- **Any one server, small or large:** the website, the database, the workers and the local models
  share one machine. A full installation has to work on about 8 cores, 16 GB of memory and no GPU:
  it runs one heavy worker, limited to 6 GB. On a larger machine the system should use more, as far
  as the owner agrees and the work needs it. `./setup.sh` sizes every part, and `./setup.sh resize`
  does it again: [ADR 0007](adr/resource-sizing.md). The local model uses an NVIDIA GPU when
  there is one; the emotion models do not yet (#284).
- **Modularity:** a model or a provider is easy to replace.
- **A full visual interface, in English.**
- Statistical tests were removed from the requirements at Noa's request.

## How we work

Two-week sprints, Thursday to Wednesday. A sprint closes the evening before the meeting with
Noa, so her feedback goes into the next one. This is nobody's main job: about 10 hours a week
each at best, so the process stays minimal.

| When | What | Length |
| --- | --- | --- |
| Wednesday 20:00, weekly | Team meeting: progress and blockers. At the end of a sprint, also [closing it and planning the next](sprint-cycle.md) | 40 minutes |
| Thursday morning | Weekly meeting with Noa. At the end of a sprint: demo, feedback, priorities | |
| Sunday | Written update in the group: what I did, what is next, where I am stuck | 2 minutes |

- **At the end of a sprint everyone has something to show,** even if it is partial.
- **Every decision is written down** in an issue, an ADR or this guide. A decision that exists
  only in WhatsApp did not happen.
- **A technical disagreement** that is not settled in writing goes to the Wednesday meeting,
  is settled there and becomes an ADR.
- **Nobody waits for anybody.** Everyone builds and tests their module alone: against service
  functions, notebooks and, in the frontend, a mock server.

### Who owns what

Each member owns a module end to end (server, background jobs, screens) and one
cross-cutting area.

| Who | Module | Folders | Cross-cutting area |
| --- | --- | --- | --- |
| Amit | Platform | `accounts` `projects` `jobs` `features` `clients` `infra` | Infrastructure, CI, deployment |
| Tamara | Questionnaires | `questionnaires` | Requirements documents, contact with Noa on result quality |
| Omri | Datasets and charts | `datasets` | Design system and Figma |
| Ran | Emotions, topic modeling | `emotions` | Shared batch engine, test infrastructure |

## From idea to feature

A significant feature goes through these steps. A small change is an issue and a pull request.

1. **Brief (half a page):** who the user is, what they want and why. Agreed with Noa.
2. **Requirements document** in `docs/requirements/` (below).
3. **Mockup** in Figma, approved before writing code.
4. **Design** (below).
5. **Tasks** of one to three days each.
6. **Server and interface in parallel,** both against the API contract; the interface uses a mock.
7. **Integration:** replace the mock and test end to end.
8. **Demo to Noa** and feedback.

### Design

| Output | Required? |
| --- | --- |
| API contract (OpenAPI) | Yes. Without it there is no parallel work |
| ERD | Only when tables are added or changed. A few lines of Mermaid |
| Sequence diagram | Not as a document, but whoever builds the feature can explain the full flow: who calls whom, what is saved where, what happens on failure |
| Class diagram | Optional. For the whole system it is generated from the code (pyreverse) when the course asks |

### Requirements document

- **User stories** with acceptance criteria in Given/When/Then.
- **Exact input and output:** which canonical fields, and the shape of the result.
- **Parameters:** ranges, defaults and validation.
- **Non-functional:** expected data size, run time, memory, cost of each LLM run.
- **Error cases:** a corrupt file, empty text, an API that is down, an invalid LLM reply.
- **Permissions:** who sees what.
- **Reproducibility:** what is saved so a result can be reproduced.
- **Out of scope:** what the feature deliberately does not do.

## Technology choices

The versions are in `backend/pyproject.toml` and `frontend/package.json`. A tool comes in only
when there is a real need for it. The choices that are not obvious:

- **RQ and Redis, not Celery:** RQ is much simpler to learn and set up, and we would not use
  most of what Celery adds.
- **DuckDB and Parquet next to PostgreSQL:** see "Where data is stored".
- **MUI, not a design system from scratch:** the most documentation, and a free DataGrid.
- **Our own `BarChart`, not a chart library** (#161). Plotly only if we show BERTopic's charts.
- **Our own login (JWT in a protected cookie, pwdlib):** simple, with no outside service.
- **TypeScript 6 with openapi-typescript,** which asks for 5: `overrides` in `package.json`.

### Server and interface contract

- **Types are generated from the server.** `npm run api:generate` builds
  `frontend/src/api/schema.d.ts` from FastAPI's OpenAPI, and CI fails when it is out of date.
- **Every error is an `ErrorResponse`,** declared as the default error of every endpoint.
- **`frontend/src/api/client.ts` is the only client.** `unwrap` returns typed data or throws
  `ApiError`. `onLoggedOut` reports every `401`, and `onPasswordChangeRequired` a `403` with
  the code `password_change_required`.

### Settings and secrets

- In development and on the server, settings come from an `.env` file that is not in git. On
  the server only its owner can read it, and Compose passes the values at run time.
- Secrets never enter an image: no `COPY .env` in a Dockerfile.
- Containers, development and production differences, and server settings:
  [`development.md`](development.md) and [`infra/README.md`](../infra/README.md).

## Data

### Canonical schema

Every uploaded file becomes two internal tables, the same for every platform (X, Reddit and
others). Analysis modules read only this schema and do not know where the data came from.

    authors: author_seq | author_id | username | population | num_posts | metadata (JSON)
    posts:   post_seq | post_id | author_id | author_seq | text | created_at (UTC) | lang | metadata (JSON)

- During the upload the user maps their columns to these fields. Platform-specific fields
  (`is_retweet`, `subreddit`) go to `metadata`.
- `author_seq` and `post_seq` are dense integers set once, at upload, in a fixed order. Batches
  are ranges of them, so batch k always returns the same rows.
- `num_posts` is counted from the posts that were kept, not mapped from a source column.
- `population` is optional, with at most four different values.

Details: [ADR 0001](adr/canonical-schema-parquet-dao.md) and
[`datasets-upload.md`](requirements/datasets-upload.md).

### Cleaning and preprocessing

- **Validation at upload, once:** encoding, dates to UTC, rows without text, duplicate ids,
  types. The user gets a report of what was kept, what was rejected and why.
- **Preprocessing per analysis, at run time:** each model needs something else. BERTopic gains
  from removing links and mentions, the emotion model works best on nearly raw text with links
  and mentions replaced by a fixed token, and an LLM gets raw text. Each module defines its
  own, with the helpers in `shared/text.py`.
- **The uploaded data never changes.**
- Filtering before a run is a parameter of the run, not cleaning. Today a run can keep only
  the posts of a range of dates and of some languages; text filters (no retweets, minimum
  length) wait for Noa. How to add a filter:
  [ADR 0005, the #252 addendum](adr/analysis-module-contract.md).

### Where data is stored

| Where | What |
| --- | --- |
| **Parquet files on disk** | Uploaded data, and row-level results such as the emotion scores of each post |
| **PostgreSQL** | Management data only: users, projects, the list of datasets, jobs, features |

- **Why not everything in PostgreSQL:** not because of volume. Analyses scan whole columns,
  which is what Parquet and DuckDB are built for. A heavy run also does not slow the database
  the whole site depends on.
- **Why keep the data and not only the results:** a user uploads once and runs several
  analyses over time.
- **A SQL source** (not built; only CSV today) would be copied to Parquet, so an analysis
  always refers to the version it ran on.

### Data policy

- **What is kept:** uploaded data, results and their parameters. Files are stored only on the
  installation's own server.
- **Who sees author-level results:** project members, and the admin.
- **Sending to an outside provider:** no text leaves the server unless the installation allows
  a provider in `LLM_PROVIDERS`, which is empty by default. Then a run on an outside model sends
  the posts and the questionnaire items to it, through the user's own key. The client approved
  sending posts to outside providers, including ones that may store them or train on them (#261).
  So the platform does not choose who gets them: OpenRouter may pass a request to any company that
  runs the model. The user is told before each start and resume that the posts go to a third
  party that may store them or train on them. They can limit it in their own account there, for
  example by requiring zero data retention (ZDR) on OpenRouter, which leaves out most popular
  models. Every OpenRouter request turns off web search, which an account can have on by default,
  because a post is untrusted text and results must be comparable.
- **Deletion:** deleting a dataset or a project also deletes its files and results. Deleting a
  dataset is not built yet (#209). A run that finished, failed or was cancelled can be deleted
  with its results, by a project owner, an admin or the member who started it (#208).
- **Git:** data never enters the repository, not even as an example.

## Projects and permissions

- **Every dataset, run and result belongs to a project.** Members work on the same data
  without copying it.
- **Two roles:** owner (manages members, deletes) and member (uploads, runs, views, deletes
  the runs they started). A project can have several owners.
- **An admin sees everything except API keys.** Only an admin creates users.

Details: [`projects.md`](requirements/projects.md) and [`auth.md`](requirements/auth.md).

## Background jobs

Processing thousands of texts takes minutes to days, so it never runs inside a request. The
server puts a job on a Redis queue and a separate worker, built from the same image as the API, runs it.

- **The `jobs` table holds every job that ever ran,** with its parameters, status and progress.
  It is also the history. A system job, such as a feature's setup, has no project or user.
- **`job_attempts` holds every attempt,** the first and each resume, with who asked for it and
  the LLM provider it used.
- **Two queues:** `light` for runs that wait for an outside service (an LLM), `heavy` for runs
  that keep the CPU busy (emotions, BERTopic). A worker runs one job from start to end, so with
  one queue everyone would wait behind a run of several days. The number of workers comes from
  `LIGHT_WORKERS` and `HEAVY_WORKERS`.
- **With a local model** a questionnaire job only waits for Ollama, which shares the cores with
  `worker-heavy` unless it runs on a GPU. It answers `OLLAMA_NUM_PARALLEL` requests at a time, which
  all the runs share, so several such runs wait for each other (#195).
- **A limit per user:** `MAX_ACTIVE_JOBS_PER_USER`, 2 by default.
- **A job never resumes by itself.** A running job with no heartbeat for 15 minutes becomes
  "interrupted", and a project member clicks Resume.
- **A run that needs a person stops, it does not fail:** a used-up quota, no credit, or a key that
  is missing or rejected. Answers already on their way are saved first. Resume can go on with
  another provider of the same model; a different model needs a new run.
- **When a user stops a run,** the replies on their way are saved too, so a resume does not ask those
  authors again. When a user cancels it, they are not saved.
- **Every job type sets its timeout.** RQ's default is 3 minutes.
- **Redis is saved to disk** (AOF), so the queue survives a restart.

Statuses, transitions and endpoints: [`jobs.md`](requirements/jobs.md).

### Saving results and recovery

A long run must survive a crash without losing work or duplicating results.

- **Fixed batches:** the unit is an author for questionnaires and a post for emotions, sorted
  and divided the same way every time.
- **One file per batch:** `data/results/job_17/part-00412.parquet`, written under a temporary
  name and then renamed. Renaming is atomic, so there is never a half-written result.
- **The files are the source of truth.** A batch is done if and only if its file exists.
- **Resume** skips the batches that have a file.
- **Errors stop the run.** The shared engine does not retry or skip. A module that can fail on
  one unit handles it itself: a questionnaire retries a provider that is down, and records why
  an author has no score.
- **BERTopic is different:** it trains on the whole corpus at once, so only the embeddings can
  be divided into batches.

Details: [ADR 0002](adr/batch-pipeline-engine.md) and [ADR 0003](adr/result-store-resume.md).

### Adding a module, a model or a provider

- **An analysis module** declares a `MODULE` object and registers in `JOB_TYPES` and
  `FEATURES`. The shared code does the rest. The contract, with an example:
  [ADR 0005](adr/analysis-module-contract.md).
- **An LLM provider** subclasses `LLMProvider` (`clients/llm/base.py`) and adds one line to
  `PROVIDERS` (`clients/llm/registry.py`). It declares `needs_api_key`, and when that is true
  `complete` receives the user's key with each request and Settings offers a field for it.
  Services do not know which one they get. One that speaks OpenAI's chat format subclasses
  `OpenAICompatibleProvider` instead, and needs only an address, a label, the models that are on
  for everyone (`recommended_models`) and its free limits. To let users turn on its other models
  it implements `list_models`, which returns only models that can answer in JSON, as far as the
  provider tells (Groq does not), and that do not search the web or act by themselves;
  `price_of`, `free_plan_of`, `weights_of` and `request_options` answer for any of them.
  `parallel_requests` says how many requests a run may send at once; it is 1 unless the provider
  says otherwise. A provider that can tell how much of an account's quota is left also implements
  `usage`, and the run form and Settings then show it. An outside provider is also added to
  `OUTSIDE_LLM_PROVIDERS` in `setup.sh`.

### Reproducibility

A result that cannot be reproduced is worth nothing to a lab. Everything that affects the
output is saved with it: parameters, model revision, prompt version and module version. This is
also what makes two runs comparable.

## Language models

The lab has no model of its own. A local model runs through Ollama on the server, so posts do
not leave it. OpenRouter and Groq are outside providers (#240), for installations that allow
them in `LLM_PROVIDERS`, with each user's personal key (API keys, below).

- **Free:** the local model. Without a GPU, a model of about 8B takes an estimated 30 to 60
  seconds per author. That suits a sample of tens of authors; thousands would take days.
- **Outside,** on the user's own account. On OpenRouter 18 models are on from the start (below).
  The free ones share a limit of about 50 requests a day, or 1,000 once the account has bought $10
  of credit, and one company runs each, so they may disappear. Groq has GPT-OSS 120B and 20B, free
  up to a daily limit, or paid, depending on the account; the free plan was about 100 requests and
  200,000 tokens a day on 28/12/2026. Whoever starts a run uses their account for it, and whoever
  resumes it uses theirs from there.
- **The starting list on OpenRouter** (`recommended_models`, chosen 02/01/2027) follows one rule, so
  it can be renewed the same way: of OpenAI, Anthropic and Google, the current strong, middle and
  low-cost model that the maker offers for general use; of xAI, Meta, Mistral, DeepSeek and Qwen,
  one leading model; the two small open GPT-OSS models we tested; and free models that ran steadily.
  Each one must have a company on OpenRouter that accepts every option we send. Versions for
  coding, security or images, and ones with limited access, are left out.
- **The user picks a model for each run,** from the local ones in `LLM_MODELS`, the ones that are
  on from the start, and the ones they turned on, without those they turned off. An outside model is never chosen for them.
- **Each user turns models on and off** in Settings › LLM account (#261), for themselves and with no
  admin approval: any model that is on from the start, a local one too, and more from what an allowed
  provider offers now. A run keeps its model when its owner turns it off, and whoever resumes the run
  does not need to turn it on.
- **On from the start does not mean tested.** `is_tested` is true only for a model we ran a
  questionnaire on, at any provider: GLM 5.3 and the two GPT-OSS ones. Any other outside model is marked "Not
  tested": it may not return the needed format, and the quality of its scores is unknown.
- **Prices** are never in our code. They come from the provider's list, in a request of their own,
  so a provider that is down hides the price and nothing else. A price that changes by the hour
  is shown at its highest.
- **One model has one id at every provider** (`model_id`), so its runs can be compared. A local
  model has its own, because it is usually a compressed version. A model that a user turned on
  shares an id only when it is known to be one of those on from the start; otherwise the id starts
  with its provider.
- **Reasoning level** (#312): the user picks Low, Medium or High for each run, and sees only the levels
  the model takes and has room for. Low is the default, and what every run used before. A model that
  does not take Low starts on its own default. Higher levels cost more and take longer, and are not
  known to give better scores. Only OpenRouter offers a choice: Groq's free plan has too few tokens a
  minute, and the local model has no levels. A provider declares this itself (`LLMProvider.abilities`).
- **Limits:** all runs on one key share its per-minute limit through Redis. A call waits up to
  about two minutes for a limit. A longer wait means that the quota is used up, and that, no
  credit, a rejected key and a missing key are separate errors that stop the run until someone
  resumes it. So is a busy company behind OpenRouter, which is not a limit of the user's account.
- **Several requests at once:** a run on an outside provider has up to `LLM_PARALLEL_REQUESTS`
  requests in flight, 8 by default (#238). An account on a free plan gets one at a time, because its
  few requests a minute would make the others wait until the run stops. A paid Groq account is known
  only from its first reply, so its run starts with one and then rises. A local model gets one on the
  processor and up to 8 on a GPU, shared by all runs; the installer sets the number (#283).
- **What is left of a quota** comes only from the provider, for the user's own key, and is
  "unknown" when it does not say. OpenRouter is asked live. Groq reports it only in its replies,
  so the last one per model is kept in Redis, with its time, until that limit is full again; the
  daily tokens left are never known. A run that needs more gets a warning and may still start.
- Hugging Face is not used as an LLM provider, only as the source of model weights.

### Validation

The biggest risk is in the research, not the technology: a good site whose scores are not
reliable enough. The validation experiment (#76) compares the model with human ratings of 30 to
50 authors, using agreement (such as weighted Cohen's kappa) and stability over repeated runs.
Noa sets the success criterion in advance. Until then, and after, the output is presented as a
research estimate of traits in text, never a diagnosis.

### Choosing each author's posts

An author can have more posts than fit in one call, and the choice affects the score, so it is
a research decision.

- **Today:** the latest posts, newest first, up to the run's number of posts and its text per author.
- **Text per author** (#312) is the user's choice for each run. Standard, the default, is 12,000 bytes:
  about 12,000 English or 6,000 Hebrew characters, and up to 80 posts. Long is four times that, up to
  320 posts, and is offered only when the model has room for it and for the reply. The limit is in
  bytes, which follow the number of tokens in every language more closely than characters do.
- **Runs with different reasoning or text are not directly comparable.** The results page says which
  ones a run used, and a resume keeps them, so it offers only providers that support them.
- **An author with too little text** gets "not enough data", not a score. The user sets the
  minimum for each run, as words in the posts sent to the LLM together, without links and
  mentions, from 1 to 1,000. The default is 30, which leaves out only authors with very
  little text. Under about 100 words a score is less reliable: the LLM may invent a
  profile instead of answering that there is not enough.
- **To compare in the experiment:** a time window that matches what the questionnaire asks
  about (PHQ-9 asks about the last two weeks), a random sample, and scoring in parts and
  averaging, which is more accurate and several times more expensive.
- "No retweets" applies only to X data, through `metadata`.

### Questionnaire library

Planned (#186). Today there is one built-in questionnaire.

- The user picks a questionnaire, adds one, or asks a single question, which is a
  questionnaire with one item.
- A questionnaire is private (its creator only) or public (everyone). Only its creator edits it.
- It has a name, instructions, items and a rating scale.
- **A questionnaire that was used in a run never changes.** Editing creates a new version.

### API keys

Each user saves one key per provider in Settings › LLM account. The list holds every provider
that needs a key and that `LLM_PROVIDERS` allows. An attempt of a run uses the key of the user
who started or resumed it, read again before each author, so removing a key stops the runs that
use it. The rules are in
[`requirements/auth.md`](requirements/auth.md#personal-llm-api-keys).

- Encrypted in the database with `API_KEYS_SECRET` from `.env`, and never written to logs,
  job params or errors.
- Never returned to the interface after saving. It shows only the end, such as `••••a3f9`.
- The admin cannot see them, not even masked.
- `accounts.service.get_llm_key` returns the decrypted key, only to pass to
  `LLMProvider.complete` or `usage`.

### Cost and quality

- **The whole questionnaire in one call per author,** not one call per question. This is the
  biggest saving.
- **Short, structured output:** scores only, and every reply is validated. The request asks for
  temperature 0 where the model takes it. Many popular models do not (GPT-6, Claude 5), so their
  answers vary more between two runs on the same posts. What was sent is saved with each run.
- **Posts are untrusted.** The model never gets tools or function calling.
- **Prompts have versions** in `prompts/`, and the version is saved with every result.
- **Planned:** the same prompt is never sent twice (#131), and a cost estimate the user approves
  before a run (#187).

## Design

- MUI with one theme inspired by the university's brand. Every value is in
  `frontend/src/design-system/theme.ts`.
- **Orange is only for highlights,** with dark text on it. White on orange is almost unreadable.
- **Open Sans is bundled** with the app, not loaded from Google Fonts, because a server may have
  no internet access. The university's official fonts cost money.

Details: [`frontend-design-system.md`](requirements/frontend-design-system.md).

## GitHub

Every change enters `main` through a pull request that was reviewed and passed CI.

- **Every task is an issue** from the template, with a description and acceptance criteria. The
  board's columns: Backlog, Ready, In Progress, In Review, Done.
- **Labels** by module and by type. **Size:** S up to a day, M up to three days; split anything
  larger.
- **Ready** means it has acceptance criteria, an API contract and a mockup.
- **Review:** a large pull request gets a review on GitHub, by a person or a review agent, and
  every comment is answered before the merge. A small one is checked with `/code-review` before
  it is opened. No formal approval on GitHub is needed. The exact rule is under "Workflow" in
  [`AGENTS.md`](../AGENTS.md). The branch is deleted after the merge.
- **AI tools are welcome,** but whoever submits code must understand it.
- **An ADR** for every significant decision: context, decision, rejected alternatives, and when
  to look at it again.

**Done** means: the acceptance criteria hold, there are tests, CI passes, it is reviewed and
merged, deployed to the server, and documented if needed.

### Public repository

The repository is public, so that other labs can read and install the platform. Everything on
GitHub is read by strangers too, and stays in the history after it is edited. The work also
involves real people's posts, a real server and people who did not ask to appear online. What
never goes in is listed under "Public repository" in [`AGENTS.md`](../AGENTS.md).

It is also a generic product, so new work goes in only if another lab or an outside contributor
would use it. Check this before the work starts, by "What belongs in the repository" in the same file.

| Where | What it holds |
| --- | --- |
| This repository | Code, instructions any installation needs, made-up examples |
| A private repository, or a person's own setup | Tools that serve only our team or one person, such as automation of our own project board |
| The installation's server | Uploaded data, results, and in `.env` its secrets and settings |
| A private message to the maintainers | Security problems that are still open |

### Deployment

CI builds and tests but does not deploy, because GitHub's machines may not be able to reach the
server. A merged change reaches users only after someone runs `./infra/deploy.sh` on the server;
the steps are in [`infra/README.md`](../infra/README.md).

### Releasing a version

Labs that installed the system get only released versions. Our own server follows `main`, so a
change is tried there first. Whoever installs it reads the version's notes in the site, before
deciding to update.

1. Check that the version is ready: everything on `main` since the last version is deployed on
   our server, a run of each analysis that changed finished there, and the `install` workflow
   passed on the commit.
2. Choose the number, `v<major>.<minor>.<patch>`: patch for fixes only, minor for something new,
   major when the lab has to do something by hand.
3. On GitHub: Releases, Draft a new release, a new tag with that number on the tested commit,
   which must be on `main`,
   notes, Publish. Keep "Set as the latest release" on. Publishing is the moment labs get it.
   To show someone a version before that, use a tag such as `v1.2.0-rc1`, marked as a
   pre-release; installations ignore it.

Write the notes for a researcher, in plain text, because the site shows them as they are
written: what is new, what was fixed, and first of all anything to do by hand, such as a new
`.env` line. Never move or reuse a published tag: an installation that has it would not update.

A version is always a commit on `main`, also an urgent fix. Installations only move to a version
that contains the one they have, so one tagged on a side branch and then squash-merged would
leave its labs unable to update.

To withdraw a bad version, publish a fixed one with a higher number. Until it is ready, delete
both the release and its tag: `./setup.sh` reads tags, so deleting only the release still
installs it. Labs that already have the bad version stay on it until the fixed one.

## Open questions

- **Questionnaires (Noa):** a score per question or a total, and whether each needs a short
  explanation.
- **Validation (Noa):** who rates the 30 to 50 authors, what counts as success, and which choice
  of posts fits the research.
- **Emotions (Noa):** which emotions to measure and show by default, and the other open
  decisions in [ADR 0006](adr/emotions-module.md).
- **Topics (Noa):** which BERTopic parameters and similarity measures to offer.
- **Data policy (Noa):** confirm the defaults above.
- **Course:** written approval for removing the statistical tests.
