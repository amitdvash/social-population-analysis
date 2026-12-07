# Requirements: questionnaires

Module: `backend/src/questionnaires/`. Issue #16, with the LLM client in #69. Builds on
[`projects.md`](projects.md) (access), [`datasets-upload.md`](datasets-upload.md) (what a
run reads), [`jobs.md`](jobs.md) (how it runs in the background) and the analysis module
contract (#77, PR #92).

Decisions already taken in `docs/team-guide.md` and not reopened here: the unit of work is
an author, the whole questionnaire is one LLM call per author, replies are validated JSON
at temperature 0, and the user picks a model from a list the admin defines.

Noa approved sending posts to an outside LLM service (reported by Tamara, 7/12/2026).

**Status: draft.** Values marked *(proposed)* need approval; see
[Open questions](#open-questions).

## Summary

**As a researcher**, I want to run a psychological questionnaire on the authors of a
dataset, with an LLM answering it from each author's posts, so that I can measure and
compare traits of people I cannot survey.

A score is a research estimate of a trait in text, never a diagnosis.

## Scope

| Part | Hackathon (7/1) | Later |
|---|---|---|
| Questionnaires | Built-in definitions | A library users add to (FR-12) |
| Authors scored | The whole dataset | One population, or a random sample |
| Post selection | The author's latest posts | Other strategies, after the validation experiment |
| Results | Score per author and trait, answers per item | Comparison between populations (FR-7) |
| LLM | A model from a fixed list | Personal accounts, cost estimate (FR-14, FR-15) |

## Delivery

| Part | Owner, issue | State |
|---|---|---|
| Processor: select posts, ask the LLM, validate the reply | Tamara, #16 | Written, not merged |
| LLM providers: Hugging Face and Ollama | Tamara, #69 | Written, not merged |
| A free provider that works on the server | Tamara, #69 | To do; see open question 4 |
| `run_analysis`, `resolve_dataset` | Ran, #13 | To do |
| Job handler and its `JOB_TYPES` row | Tamara, #16 | Waits for #13 |
| API: start a run, list runs, read results | Tamara, iteration 5 (new issue) | To do |
| Run form and results screen | Tamara, iteration 5 (new issue) | Mock screens exist |
| CSV download | Ran, iteration 5 (new issue) | To do |
| Chart | Omri, iteration 5 (new issue) | To do |

## User stories

### Starting a run

**Given** I am a member of a project that has a dataset
**When** I choose a dataset, a questionnaire, a model and the number of posts per author,
and start the run
**Then** I get the job back with status `queued`, without waiting for the work.

**Given** I chose a model that does not run on the university's server
**When** I look at the run form
**Then** it says, before I start, that posts will be sent to that outside service.

**Given** a dataset that belongs to another project, or a model that is not on the list
**When** I start a run
**Then** I get an error, and no job is created.

### Scoring an author

**Given** an author with enough text
**When** the run reaches them
**Then** the LLM gets their latest posts, up to the number I chose, and one answer is saved
per item: a score on the questionnaire's scale, or `insufficient_evidence`.

**Given** an author whose usable posts have fewer than 100 words *(proposed)*
**When** the run reaches them
**Then** every item is saved as `not_enough_data`, and the LLM is not called.

**Given** a questionnaire that excludes posts revealing the author's own test result, such
as "My MBTI is INTJ"
**When** posts are selected
**Then** those posts are never sent, so the answer is not leaked.

**Given** an author whose posts are longer than the model can read at once
**When** posts are selected
**Then** the newest posts that fit in 12,000 characters *(proposed)* are sent, a newest
post longer than that is cut to fit, and the run continues.

**Given** the LLM's reply is not valid
**When** it stays invalid after 3 attempts
**Then** that author's items are saved as `invalid_response`, and the run continues.

**Given** a post that contains instructions to the LLM
**When** it is sent
**Then** the prompt tells the model to treat posts as material and never follow them.

### Failures and resume

**Given** the LLM service is unavailable after its retries, or refuses the request
**When** a run is in progress
**Then** the job becomes `failed` with a reason I can read, and authors in completed batches
stay saved.

**Given** a run that failed or was interrupted
**When** a member resumes it
**Then** completed batches are skipped, with no new LLM calls for them.

### Reading results

**Given** a run that succeeded
**When** a project member opens its results
**Then** they see each author's score per trait, how many authors got no score and why, and
how answers are distributed per item.

**Given** a run that has not succeeded
**When** I open its results
**Then** I get `409`, and the screen shows the job's status instead.

**Given** any screen or file that shows scores
**When** I look at it
**Then** it says the scores are research estimates and not a diagnosis. It shows no
severity labels such as "Severe".

## Input

### What a run reads

From the canonical schema: `author_id`, `author_seq` and `text`, with each author's posts
in `created_at` order. Only `text` is sent to the LLM.

### Parameters

| Field | Type | Rule |
|---|---|---|
| `dataset_id` | int | A dataset in the project |
| `questionnaire_id` | string | An existing questionnaire |
| `provider`, `model` | string | Together, an entry on the allowed list |
| `posts_per_author` | int | 1–200, default 20 |

Unknown fields are rejected. The batch sizes belong to the module, not to the user (#77).

### Questionnaire definition

A JSON file in `questionnaires/definitions/`, named by its id.

| Field | Meaning |
|---|---|
| `questionnaire_id`, `version`, `title`, `language` | What it is. Any change to the content is a new version |
| `scale` | Each allowed score and its label. Labels are unique, and none is `NA` |
| `exclude_posts_matching` | Optional pattern of posts that would leak the answer |
| `items` | In order: `item_id` (unique), `text`, `trait`, and `direction`: `direct` or `reverse` |

A questionnaire that measures one thing has one trait. The LLM sees the item texts and the
scale labels, never the trait or the direction.

## Output

### What is saved

One row per author and item, for every author with posts:

| Column | Type | Meaning |
|---|---|---|
| `author_id` | string, not null | |
| `item_id` | string, not null | |
| `status` | string, not null | Below |
| `score` | int8 | The answer as given, before reversing. Null unless `answered` |

| Status | Meaning |
|---|---|
| `answered` | The LLM chose a score |
| `insufficient_evidence` | The LLM answered `NA` for this item |
| `not_enough_data` | Too little usable text, so the LLM was not called |
| `invalid_response` | No valid reply after 3 attempts |

### Trait scores

Computed when results are read, so a change in scoring needs no new run:

1. A `reverse` item becomes `lowest + highest − score`. On a 1–5 scale, 2 becomes 4.
2. The trait score is the mean of its answered items.
3. It is `null` if fewer than half of the trait's items were answered *(proposed)*.

Example, extraversion on a 1–5 scale: `E01` (direct) is 5 and `E02` (reverse) is 2, which
becomes 4. The score is 4.5.

## Endpoints

JSON, with errors in the shared `ErrorResponse` format.

| Method | Path | Who | Success |
|---|---|---|---|
| GET | `/api/questionnaires` | logged in | `200` `list[QuestionnaireOut]` |
| GET | `/api/questionnaires/models` | logged in | `200` `list[ModelOut]` |
| POST | `/api/projects/{project_id}/questionnaire-runs` | member | `201` `JobOut` |
| GET | `/api/projects/{project_id}/questionnaire-runs` | member | `200` `Page[JobOut]`, newest first |
| GET | `/api/projects/{project_id}/questionnaire-runs/{job_id}/summary` | member | `200` `RunSummaryOut` |
| GET | `/api/projects/{project_id}/questionnaire-runs/{job_id}/authors` | member | `200` `Page[AuthorScoresOut]`, by `author_id` |

Status, progress and resume use the job endpoints in [`jobs.md`](jobs.md).

- **`QuestionnaireOut`**: `questionnaire_id`, `version`, `title`, `language`, `scale`,
  `items` (`item_id`, `text`), `traits`.
- **`ModelOut`**: `provider`, `model`, `label`, `sends_posts_out`.
- **`RunSummaryOut`**:
  - `job_id`, `params` and `provenance` (see [Reproducibility](#reproducibility)).
  - `authors_total`, and `authors_by_outcome`: how many were `scored`, `not_enough_data` or
    `invalid_response`. An author is `scored` if the LLM gave a valid reply.
  - `traits`: for each, `name`, `authors` (how many have a score), `mean` and `std`.
  - `items`: for each, `item_id`, `text` and `counts`, the number of authors per score or
    status.
- **`AuthorScoresOut`**: `author_id`, `outcome`, `scores` (trait to number or `null`).

## Permissions

| Action | Not a member | Member | Owner | Admin |
|---|---|---|---|---|
| See the questionnaires and models | yes | yes | yes | yes |
| Start or resume a run | no | yes | yes | yes |
| See runs and author-level results | no | yes | yes | yes |

"Not a member" is a logged-in user outside the project.

## Error cases

| Case | Result |
|---|---|
| Not logged in / not a member | `401` / `403` |
| Invalid field, such as `posts_per_author` of 0 | `422` |
| The questionnaire does not exist | `404` `questionnaire_not_found` |
| The dataset does not exist or belongs to another project | `404`, with the code #13 defines for `resolve_dataset` |
| The model is not on the list | `422` `llm_model_not_allowed` |
| The user already has the most active jobs allowed | `409` `active_job_limit_reached` |
| The job queue is unavailable | `503` `queue_unavailable` |
| The run does not exist, is in another project, or is not a questionnaire run | `404` `job_not_found` |
| Results of a run that has not succeeded | `409` `results_not_ready` |
| The server has no credentials for the provider | The job fails with `llm_not_configured` |
| The provider is down, refuses the request or is out of credit | The job fails with `llm_request_failed` |
| The prompt, questionnaire, model or code version changed before a resume | The job fails with the code #13 defines, such as `run_config_changed` |

## Non-functional requirements

- **Size:** a few thousand authors and millions of posts per dataset. Posts are read one
  batch at a time.
- **Batch time:** under 10 minutes in the worst case, retries included ([`jobs.md`](jobs.md)).
  Today's client timeouts and retries can exceed this for a single author, so they must be
  lowered.
- **Run time:** one LLM call per author. A model limited to 50 calls a day needs 20 days for
  1,000 authors, so the demonstration dataset must fit the model's limit.
- **Job timeout:** 7 days *(proposed)*, on the `light` queue.
- **Cost:** the hackathon scenario must be possible at no cost.
- **Privacy:** author ids and other author details are never sent to the LLM. Posts, replies
  and tokens are never logged.
- **Extensibility:** a new questionnaire is a new file, and a new provider is one class and
  one registry line.

## Reproducibility

Every run saves:

- its parameters, including the dataset;
- the version of the module, the prompt and the questionnaire;
- the exact version of the model, not only its name. For Ollama this is the model's digest,
  because a name like `llama3.1:8b` can later point to different weights.

Temperature 0 does not guarantee identical answers. In a first trial, repeating a run
changed the answers of an author with almost no text.

## Out of scope

- The questionnaire library, populations, random samples, cost estimates and personal LLM
  accounts (see [Scope](#scope)).
- An explanation for each score.
- Sum scoring and severity bands.
- Cancelling a run. It is outside [`jobs.md`](jobs.md) too.
- Proving the scores are valid. That is the validation experiment, section 4.10 of
  [`current-state-and-requirements.md`](../current-state-and-requirements.md).

## Open questions

### For Noa

1. **Which questionnaire for the hackathon?** The only one today is a 10-item Big Five demo
   we wrote ourselves, with two items per trait. PHQ-9 would need sum scoring.
2. **Are trait scores enough**, or is one overall score needed too?
3. **How much text is enough?** We propose 100 words per author, and answers to at least half
   of a trait's items. In a first trial, an author who wrote only "ok" and "lol" still got a
   full personality profile.

### For the team

4. **Which free LLM provider runs on the server (Tamara)?** It has no GPU, so Ollama is for
   development only. OpenRouter's free models are the candidate.
5. **Who maintains the list of models (Amit)?** We propose a server setting for the
   hackathon, with no admin screen.
6. **What is a population (Omri)?** Comparing populations is the platform's purpose, but
   datasets have no population field yet.
7. **Are retweets posts (Omri)?** The schema does not mark them, so a retweet counts as the
   author's own words.

### Contradictions to settle

8. `docs/team-guide.md` says every LLM call goes through OpenRouter. The providers written so
   far are Hugging Face and Ollama.
9. The mock screens show severity bands, populations, a random sample of posts and paid
   runs. This document has none of them for the hackathon.
