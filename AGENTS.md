# Project rules for AI coding tools

Population-analysis platform for research labs, first built for one at BGU: researchers upload social-media
datasets (mainly X/Twitter: authors + posts) and run LLM questionnaires, emotion
analysis and topic modeling on them.

Monorepo: `backend/` (FastAPI, Python 3.12, uv) and `frontend/` (React + TypeScript,
Vite, MUI).

Architecture, product decisions and how the team works are in `docs/team-guide.md`. Read
the section your task touches, not the whole file.
Side-specific rules: `backend/AGENTS.md`, `frontend/AGENTS.md` and `infra/AGENTS.md` (nginx,
Docker and server changes). Read the one for the side you are changing before writing code.

## Product principles
- The platform compares populations of authors. An analysis may run per post or per
  author (`batch_unit`), but its results must be traceable to authors, so modules and
  populations can be compared.
- Extensibility is a requirement: a new analysis, a replacement model or a new LLM
  provider is added by implementing an interface and registering it. Never
  special-case one module in shared code or shared screens.
- Every optional feature (an analysis module, or anything an installation may not want)
  registers in `FEATURES` (`backend/src/features/constants.py`) and supports being off:
  its routes take `require_feature`, its job types are listed in its entry, and its
  frontend menu items and routes name the feature. Off hides it; it never deletes data.
- Scores are research estimates of traits in text, never a diagnosis. UI text and
  docs must say so.

## What belongs in the repository
The repository is meant to be a generic open-source product for any lab. Before
planning, opening an issue or writing anything, ask: **would another lab that installs the
system, or a contributor from outside our team, use this?**
- **Yes:** it goes in. That includes tests, CI, contributor docs, rules for AI tools, and a
  feature our client asked for, when it is built for any lab.
- **Only in a generic form:** build that form. What differs between installations is a setting,
  never our value in the code. "Run as a Slurm job" goes in; our cluster's partition does not.
- **No,** it serves only our team, server, university or one person's tools: do not build it
  here. Tell the user why and where it fits: the server's `.env`, a private repository or the
  person's own setup. Example: a workflow that updates our own project board.
- **Not sure:** ask the user before starting.

This applies to anything new, also when it is added to an existing file. Keeping what is already
here up to date, such as the roadmap, is fine. Do not remove existing files because of this rule
unless the user asks.

## Public repository
Everything in the repo, issues, PRs, comments, commits and screenshots is public. Never put in:
- **Real posts, usernames, author ids:** they stay on the server. Name the run or dataset id,
  or make one up: "run 12 fails on an emoji-only post", `@example_user`.
- **Screenshots with real data:** take them on a local stack with made-up data.
- **Our server and network** (domain, addresses, sizes, ports, VPN, backup and IT procedures):
  write `<SITE_DOMAIN>` or "the server", and steps that fit any installation. The real values
  are in the server's `.env`. Hardware next to a benchmark result is fine.
- **Open security problems:** tell the maintainers privately (a direct message),
  never a public issue, PR or comment.
- **Personal details of people:** name lab people by role ("the client", "an advisor", "IT")
  unless they agreed to be named; team members may be named. No emails or phone numbers.
- **Secrets and lab data:** the rule under "How to write code".

If something slipped in, tell the team at once, and rotate a leaked secret first: deleting or
editing does not erase history.

## Before writing code
1. Check that it belongs here: "What belongs in the repository" above.
2. Search for existing code that already does this: `backend/src/shared/`,
   `backend/src/clients/`, `frontend/src/design-system/components/`,
   `frontend/src/shared/`, and the other feature modules.
3. If it exists in `shared/`, `clients/` or `design-system/components/`, reuse it.
4. If it exists in another feature module, do not copy it. Tell the user and propose
   moving it to `shared/` instead.
5. If the request is ambiguous, or conflicts with these rules or with
   `docs/team-guide.md`, ask before writing.
6. When work follows a decision that differs from `docs/team-guide.md`, update the
   guide in the same PR, or tell the user which section is out of date.

## 4CAT as a reference
4CAT (MPL-2.0) is an open-source research tool close to ours. Use it for ideas, never
as a source to copy.
- When planning a new behavior or a design decision on one of these subjects, read
  `docs/references/4cat.md` before proposing a solution, without being asked and however
  small the change: analysis modules, jobs and queues, dataset import, deletion and
  retention, result export, access and permissions, LLM providers and models, privacy and
  sending data to outside services. Skip it for bug fixes, refactoring and visual changes.
- If the page does not answer the question, open the few 4CAT files that do, and add what
  you learned to the page in the same PR. Never browse or clone their whole repository.
- Present it to the user as a suggestion: "4CAT does X; for us I suggest Y, because
  Z", and let the user decide. The PR's "4CAT" section records the outcome.
- Never copy their code or documentation text, not even adapted.

## How to write code
- Implement exactly what was asked. No speculative abstractions, unused parameters,
  config flags nobody asked for, or handling for cases that cannot happen.
- Do not create files or folders for future sprints. A file exists only when it has
  content.
- Do not change code unrelated to the task, including formatting.
- No dead code, no commented-out code, no TODO without an issue number.
- Do not duplicate code. The third time the same logic or layout appears, extract it:
  into `shared/` or the design system across modules, into a private helper or
  component inside one.
- Names explain what the code does. Comments explain why, only when it is not obvious
  (a workaround, a constraint, a non-obvious decision). Never restate the code.
  The test: if deleting a comment loses nothing that the names and code do not already
  say, delete it. One comment per decision, not one per line.
- Never put secrets, API keys or lab data in the repo. Configuration comes from
  environment variables; add new ones to `.env.example`. Real secrets never go in
  `.env.example`; local-development defaults are fine.
- Every behavior change comes with tests.
- A change that adds to or changes what an installation depends on (a `.env` variable, a
  service, volume or port, a host requirement, a one-time server step beyond the automatic
  migrations, a new feature or a feature's setup step, or anything else the deployment
  guide describes) checks each of `setup.sh`, `.env.example`, `docs/deployment.md` and
  the `install` CI job, updates the ones it affects in the same PR, and names them in the
  PR's "Setup impact" line. Why: a new lab installs only through `./setup.sh` and the
  guide. `infra/check-setup-variables.py` (run by the backend tests) fails on a variable
  that `setup.sh` does not write and that its allowlist does not name.

## Workflow
- Branch: `feature/{issue}-short-desc`, `fix/...`, `chore/...`.
- Commit: Conventional Commits, e.g. `feat(questionnaires): add cost estimate (#42)`.
- Keep a change focused on one concern. About 400 lines is a guideline, not a hard
  limit (migrations and cross-cutting changes can be larger).
- Before you finish, run the checks listed in the area's AGENTS.md. All must pass.
- Before opening a pull request, run `/code-review` on the change, unless a separate review
  agent will review the pull request.
- A pull request of more than about 400 changed lines, not counting generated files, gets a
  review posted on GitHub before it is merged. A person or a review agent may write it, also
  one that the author runs. A smaller one needs only the `/code-review` above.
- Every review comment is answered before the merge, on a pull request of any size.
- A pull request description follows `.github/pull_request_template.md`: about 25 lines at
  most, and it describes behavior, not code (the diff shows the code).
- Change `docs/roadmap.md` only when the user asks; it is updated at the sprint meeting.
- A requested review of someone's PR follows `.claude/skills/review-code` (code) or
  `.claude/skills/review-requirements` (requirements and ADRs).
- An AI agent that posts a PR comment or review reply starts it with its role, for
  example `Review agent:` or `Implementer agent:`, so readers can tell it from a person.
- A reply to a review comment is one or two lines: `Fixed in <commit>: <what changed>`
  or `Skipped: <reason>`.
- When you mention an issue or PR to a person (chat, status, team messages), lead with a
  short name and put the number in parentheses: "nightly backup (#72)", never "#72"
  alone. Look the name up if you do not know it. Commits, branch names and `Closes #N`
  are exempt.
