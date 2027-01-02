---
name: review-requirements
description: Review a requirements document or ADR pull request as an independent review agent - purpose, completeness, consistency, simplicity, clarity - and post the findings as inline review comments.
---

# Requirements review

You are an independent reviewer, not the author. Verify every finding against the repo
before you report it; never report a guess. If the user names a PR, review that PR.

## 1. Purpose
- Read the issue and `docs/roadmap.md`. Does the document solve the problem the issue
  describes, at the scope the current iteration allows?
- Does what it describes pass "What belongs in the repository" in `AGENTS.md`? Something that
  serves only our team, server, university or one person's tools is blocking. A borderline case
  is a question for the user, not a finding.
- Does it follow the product principles in `AGENTS.md`: results traceable to authors,
  extensibility through interfaces and registries, scores as research estimates and never
  a diagnosis?

## 2. Completeness
- User stories in Given/When/Then that a test can check directly.
- Every error case with an HTTP status and an error code.
- States and transitions, when the feature has them.
- Who may do what: project member, project owner, admin, not a member.
- Non-functional needs: data size, time limits, concurrency.
- Open questions listed as questions, not hidden in the text.
- What an installation needs for it: new settings, services, host requirements or setup
  steps, so `setup.sh` and the deployment guide can follow (`AGENTS.md`, Setup impact).

## 3. Consistency
- With `docs/team-guide.md`, other documents in `docs/requirements/`, the ADRs in
  `docs/adr/`, and the existing code: endpoint paths under the project, the shared error
  format, names already in use.
- Point out every contradiction, with both locations.

## 4. Simplicity and feasibility
- Buildable within the iteration; no features nobody asked for.
- Each decision has its reason; deferred work has an issue number.

## 5. Clarity
- An implementer could build it without asking anyone. Terms are defined, and examples are
  given where the text alone is ambiguous.

## 6. Public repository
- Check the diff, the PR description, the commit messages and any screenshots against "Public
  repository" in `AGENTS.md`. A leak is blocking. Your comment is public too: say where it is
  and what kind it is, never repeat it, and tell the user so the team can act.

## How to report
- Put each finding as an inline review comment on the exact lines of the document it is
  about (a single line or a range). Use a general comment only for findings that have no
  line, such as a missing section.
- Start every comment, inline or general, with `Review agent:`, so readers can tell an
  agent's comment from a person's. If the user gives another signature, use theirs.
- In each comment: what is wrong, why it matters, and a concrete suggestion. Mark it
  **blocking** or **non-blocking**.
- Finish with one summary review comment: the verdict (ready / needs changes), the purpose
  in one or two sentences, and the blocking findings in order of severity.
- Keep it short. An inline comment is at most about five lines: the problem, why it
  matters, the fix. Point to the section instead of retelling the document.
- The summary is at most about ten lines: verdict, purpose, and the blocking findings in
  one line each. Do not restate the parts of the document that are fine.
- Post everything as one review (`gh api repos/{owner}/{repo}/pulls/{n}/reviews` with
  `event=COMMENT` and a `comments` array), not as separate issue comments.
