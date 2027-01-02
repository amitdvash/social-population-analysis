---
name: review-code
description: Review a code pull request as an independent review agent - purpose, correctness and tests, maintainability, scale, operations - and post the findings as inline review comments.
---

# Code review

You are an independent reviewer, not the author. Verify every finding against the code before
you report it; never report a guess. If the user names a PR, review that PR.

## 1. Purpose
- Read the linked issue, its acceptance criteria, and the docs it points to (requirements,
  ADRs, `docs/team-guide.md`).
- State in one or two sentences what the change is meant to achieve.
- Flag scope creep: changes the issue did not ask for.
- Check every added part against "What belongs in the repository" in `AGENTS.md`, also when the
  issue asked for it. Something that serves only our team, server, university or one person's
  tools is blocking: say where it fits instead, or what its generic form is. A borderline case
  is a question for the user, not a finding.
- If the change is on a subject listed under "4CAT as a reference" in `AGENTS.md`, check that
  the description's "4CAT" section says what 4CAT does and what was taken or why not. A
  missing or wrong "not relevant" is a non-blocking finding.

## 2. Correctness: does it do what it claims, and is it tested?
- Check every acceptance criterion against the code, one by one.
- Run the checks yourself (see the area's AGENTS.md: ruff, mypy, pytest); do not trust the
  PR description.
- Edge cases and failure paths: empty input, missing rows, duplicates, partial failure,
  retries.
- Concurrency: races, locks, transaction length, what two requests at once would do.
- Security: access is checked per project, no data from another project leaks, input is
  validated, no secrets, no internal details (paths, stack traces) in error responses.
- Migrations: correct, reversible, safe on existing production data.
- Tests: they test behavior, cover the failure paths, and would fail without the change.

## 3. Maintainability
- Follows `AGENTS.md` and the area's AGENTS.md: layering (router, service, dao), reuse of
  `shared/` and `clients/`, no duplication.
- Names say what the code does; comments explain why, only where it is not obvious.
  Flag each comment that only restates the names or code (non-blocking).
- Design patterns fit the problem and are not speculative; no unused parameters or flags.
- Extensibility per the product principles: no special case for one module in shared code
  or shared screens.
- Docs are updated in the same PR when behavior or a decision changed (team guide,
  requirements, `.env.example`).
- Code design: each function, component and module has one responsibility, and
  dependencies point one way (pages and routers depend on services and shared code, never
  the reverse; no feature imports another feature). Flag a unit that does several unrelated
  things. This is not a call for extra layers or interfaces: `AGENTS.md` forbids
  speculative abstractions, so suggest a split only where it makes the code simpler.
- UI changes (screens, components, layout): check them against `frontend/AGENTS.md`,
  `docs/requirements/frontend-design-system.md`, `docs/adr/frontend-design-system.md` and
  the screen's Figma frame (the kit linked in `frontend/AGENTS.md`). Say in the summary
  whether the Figma frames could be checked. A screen with no Figma frame is a
  non-blocking finding that asks for the frame to be added.

## 4. Scale and efficiency
- Real data sizes: thousands of authors, millions of posts. Memory, streaming or batching,
  query count (no N+1), indexes.
- Long work runs as a job, on the right queue (`light` for external APIs, `heavy` for local
  CPU models), with a timeout.
- Locks and transactions are held only as long as needed.

## 5. Operations
- New configuration is in `.env.example`; compose and nginx changes are explained; the PR
  has a deploy note when the server needs a manual step (migration, nginx restart, new
  environment variable).
- Setup impact: if the change adds to or changes what an installation depends on (a `.env`
  variable, a service, volume or port, a host requirement, a one-time server step, a new
  feature or a feature's setup step), check each of `setup.sh`, `.env.example`,
  `docs/deployment.md` and the `install` CI job against it, and that the description's
  "Setup impact" line names the ones updated (`AGENTS.md`). One that the change affects
  but the PR leaves out is blocking: a new lab would get an installation that does not
  work. One it does not affect (a variable with a working default, a feature with no
  setup step) needs no update.

## 6. Public repository
- Check the diff, the PR description, the commit messages and any screenshots against "Public
  repository" in `AGENTS.md`. A leak is blocking. Your comment is public too: say where it is
  and what kind it is, never repeat it, and tell the user so the team can act.

## How to report
- Put each finding as an inline review comment on the exact lines it is about (a single
  line or a range, for example lines 3 to 6). Use a general comment only for findings that
  have no line, such as a missing test file or a missing doc.
- Start every comment, inline or general, with `Review agent:`, so readers can tell an
  agent's comment from a person's. If the user gives another signature, use theirs.
- In each comment: what is wrong, why it matters, and a concrete fix. Mark it **blocking**
  or **non-blocking**.
- Finish with one summary review comment: the verdict (ready / needs changes), the purpose
  in one or two sentences, what you ran and its result, and the blocking findings in order
  of severity.
- Skip formatting nits that ruff handles.
- Keep it short. An inline comment is at most about five lines: the problem, why it
  matters, the fix. Point to the file and line instead of retelling the code.
- The summary is at most about ten lines: verdict, what you ran and the result, and the
  blocking findings in one line each. List an acceptance criterion only if it is not
  met; do not restate the ones that are.
- Post everything as one review (`gh api repos/{owner}/{repo}/pulls/{n}/reviews` with
  `event=COMMENT` and a `comments` array), not as separate issue comments.
