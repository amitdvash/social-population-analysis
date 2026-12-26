# Project rules for AI coding tools

Population-analysis platform for a BGU research lab: researchers upload social-media
datasets (mainly X/Twitter: authors + posts) and run LLM questionnaires, emotion
analysis and topic modeling on them.

Monorepo: `backend/` (FastAPI, Python 3.12, uv) and `frontend/` (React + TypeScript,
Vite, MUI).

The full plan, architecture and decisions are in `docs/team-guide.md` (Hebrew).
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

## Plan and pace
`docs/roadmap.md` (Hebrew) lists what each team member must finish in each iteration to
reach the hackathon on 24/12. At the start of every task:
1. Read it and find the current iteration by today's date.
2. Find who you are working with: look up their GitHub user (`gh api user --jq .login`)
   in the table at the top of the file. If that fails, ask.
3. If the requested task is not among their tasks in the current iteration, say so in
   one line, then do what they asked. This is a heads-up, not a block.
4. If the iteration ends within three days and some of their tasks are still open, tell
   them how many days are left and which tasks remain.

Change `docs/roadmap.md` only when the user asks; the plan is updated at the sprint
meeting (`docs/sprint-cycle.md`). When a task is done, remind the user to update its
issue status on the project board.

## Before writing code
1. Search for existing code that already does this: `backend/src/shared/`,
   `backend/src/clients/`, `frontend/src/design-system/components/`,
   `frontend/src/shared/`, and the other feature modules.
2. If it exists in `shared/`, `clients/` or `design-system/components/`, reuse it.
3. If it exists in another feature module, do not copy it. Tell the user and propose
   moving it to `shared/` instead.
4. If the request is ambiguous, or conflicts with these rules or with
   `docs/team-guide.md`, ask before writing.
5. When work follows a decision that differs from `docs/team-guide.md`, update the
   guide in the same PR, or tell the user which section is out of date.

## 4CAT as a reference
4CAT (MPL-2.0) is an open-source research tool close to ours. Use it for ideas, never
as a source to copy.
- Only when designing a new subsystem or a cross-module interface (not for bug fixes
  or small features), read `docs/references/4cat.md`.
- Open a 4CAT source file only if that page links it for the subject at hand. Never
  browse or clone their whole repository.
- Present it to the user as a suggestion: "4CAT does X; for us I suggest Y, because
  Z", and let the user decide.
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
- Before opening a pull request, run `/code-review` on the change.
- A pull request description is short, about 25 lines at most, and describes behavior,
  not code (the diff shows the code):
  - What and why, in one to three sentences, and `Closes #N`.
  - Changes: a few bullets, one line each.
  - Decisions for the reviewer: only the non-obvious ones, one line each.
  - Tested: what you ran and any manual check, in one or two lines.
  - Deploy: the steps the server needs (migration, new env var, nginx restart), or "none".
  - Setup impact: "none", or which of `setup.sh`, `.env.example`, `docs/deployment.md`
    and the `install` CI job were updated (How to write code, above).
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

## Environment check
Once per session, before the first code edit, run `claude plugin list` and check
that `pyright-langserver` is on the PATH. `.claude/settings.json` enables two project
plugins but does not install them. If either plugin is missing or not enabled, or the
binary is not found, stop and give the user the exact commands to run:

    npm install -g pyright
    claude plugin install pyright-lsp@claude-plugins-official --scope project
    claude plugin install security-guidance@claude-plugins-official --scope project

Then ask them to restart the session.
