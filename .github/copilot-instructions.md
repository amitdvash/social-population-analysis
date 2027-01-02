# Copilot instructions

Follow the rules in `AGENTS.md` (repo root) and in `backend/AGENTS.md` for backend
work. Architecture and decisions are in `docs/team-guide.md`. The most important rules:

- Before starting, check that the work is useful to another lab or an outside contributor,
  not only to our team or server: "What belongs in the repository" in `AGENTS.md`.
- Search `shared/`, `clients/` and other modules before writing new code.
  If the same code exists in another feature, propose moving it to `shared/`.
- Put code in the right file: logic in `service.py`, queries in `dao.py`,
  endpoints in `router.py` (thin), background work in `tasks.py`.
- Dependency direction: router -> service -> dao -> models. Analysis modules
  never import each other.
- Write the minimum that solves the task. No unused code, no unrelated changes,
  no files for future sprints.
- Type hints everywhere; Google-style docstrings, short; comments explain why.
- Never load a full dataset into memory; use the batch pipeline.
- No secrets or lab data in the repo. It is public: follow "Public repository" in
  `AGENTS.md`, in code, commit messages and review comments.
