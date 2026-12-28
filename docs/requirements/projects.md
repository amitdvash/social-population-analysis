# Requirements: projects and membership

Module: `backend/src/projects/`. Issue #38. User stories in Given/When/Then, per
`docs/team-guide.md`'s requirements-doc template. Builds on [`auth.md`](auth.md)
(`users`, `get_current_user`, the platform roles `admin` and `user`).

Decisions already taken in `docs/team-guide.md` ("Projects and permissions") and not
reopened here:
- Every dataset, job and result belongs to a project.
- A project has an owner, who adds other users; everyone in the project works on the
  same data, without copying it.
- Two project roles: owner (manages members, deletes) and member (uploads, runs,
  views, deletes the runs they started). The platform admin sees everything.
- Projects are in the data model from the start, even before the member-management
  screen exists.

## Summary

**As a researcher**, I want a project that holds my datasets and runs, and to add
the colleagues I work with, so that we work on the same data and nobody else sees it.

**As the lab admin**, I want to see and manage every project, so that I can help
when an owner is unavailable and check what data is on the platform.

## User stories

### Creating and listing projects

**Given** I am logged in
**When** I create a project with a name
**Then** the project is created, I am its owner, and I get it back with
`my_role: "owner"`.

**Given** I am logged in as a `user`
**When** I list projects
**Then** I see only the projects I am a member of, with my role in each, sorted by
name (then id, since names are not unique).

**Given** I am logged in as an `admin`
**When** I list projects
**Then** I see every project, in the same order; `my_role` is my project role where I
am a member, and `null` elsewhere.

**Given** I am a member of a project, or an admin
**When** I open the project
**Then** I get its name, creation date and my role.

### Managing members

**Given** I am an owner of a project, or an admin
**When** I add a user by email, as `member` or `owner`
**Then** they see the project in their list and can open it.

**Given** I am an owner of a project, or an admin
**When** I add an email that has no account or belongs to a deactivated account
**Then** I get the same `404` in both cases, and nothing changes.

**Given** I am an owner of a project, or an admin
**When** I add a user who is already in the project
**Then** I get `409`, and nothing changes.

**Given** I am a member of a project
**When** I list its members
**Then** I see each member's user id, email, full name, role, whether the account is
active, and when they were added.

**Given** I am an owner of a project, or an admin
**When** I remove a member, or another owner
**Then** they no longer see the project. Datasets they uploaded and jobs they ran stay
in the project.

**Given** I am the only active owner of a project
**When** I or an admin try to remove me
**Then** I get `400`, so a project always has an owner who can log in. Owners whose
accounts are deactivated do not count.

**Given** I am the owner of a project and want to hand it over to a colleague
**When** I add them with role `owner`, wait for that to succeed, and then remove myself
**Then** they are the project's owner and I no longer have access. There is no
"change role" action: a role changes only by removing and adding again, and adding
the new owner first means the project is never left without one.

**Given** the only owner of a project is deactivated by an admin
**When** the project's members keep working
**Then** the project and its members stay as they are, and members keep full member
access. Nothing happens automatically: nobody is promoted. An admin can add a new
owner, and can then remove the deactivated one.

**Given** I am a `member`, not an owner
**When** I try to add or remove members
**Then** I get `403`.

### Access from other modules

**Given** I am not a member of a project and not an admin
**When** I call any endpoint under `/api/projects/{project_id}/`, including ones from
other modules (datasets, jobs, results)
**Then** I get `403`, whether or not the project exists.

**Given** I was removed from a project
**When** I make my next request to it
**Then** I get `403`. Membership is checked on every request, not stored in the
session.

## Input and output

### Endpoints

All JSON, errors in the shared `ErrorResponse` shape. Every endpoint needs a logged-in
user (`get_current_user`).

| Method | Path | Who | Request | Success |
|---|---|---|---|---|
| POST | `/api/projects` | logged in | `name` | `201` `ProjectOut` |
| GET | `/api/projects` | logged in | query: `page`, `page_size` | `200` `Page[ProjectOut]` |
| GET | `/api/projects/{project_id}` | member | none | `200` `ProjectOut` |
| GET | `/api/projects/{project_id}/members` | member | none | `200` `list[MemberOut]` |
| POST | `/api/projects/{project_id}/members` | owner | `email`, `role` | `201` `MemberOut` |
| DELETE | `/api/projects/{project_id}/members/{user_id}` | owner | none | `204` |

"member" means any project role; "owner" means the `owner` role. An admin passes both.

`ProjectOut`: `id`, `name`, `created_at`, `my_role` (`owner`, `member` or `null`).
`MemberOut`: `user_id`, `email`, `full_name`, `role`, `is_active`, `added_at`.

The member list is not paginated: a project has a handful of members.

### Dependencies for every module

`projects/dependencies.py` exposes two FastAPI dependencies. Every endpoint that
touches project data uses one of them, and never checks membership by hand (backend
rule in `backend/AGENTS.md`):

| Dependency | Passes | Returns | Fails with |
|---|---|---|---|
| `get_project_member` | any project role, or admin | `ProjectAccess` | `403`; `404` for an admin |
| `require_project_owner` | `owner`, or admin | `ProjectAccess` | `403`; `404` for an admin |

For a non-admin, a missing membership row means `403`, whether or not the project
exists. For an admin who is not a member, the dependency looks up the `projects` row
and returns `404` if it does not exist, so no endpoint runs for a project that is not
there.

`ProjectAccess` (in `projects/types.py`): `project_id`, `user` (the current user) and
`role` (`owner`, `member`, or `None` for an admin who is not a member).

Both read `project_id` from the **path**, so every project-scoped endpoint lives under
`/api/projects/{project_id}/...`:

```python
@router.get("/api/projects/{project_id}/datasets")
def list_datasets(access: ProjectAccess = Depends(get_project_member)) -> Page[DatasetOut]:
    ...
```

A resource that has its own id (a dataset, a job) is reached through its project, for
example `/api/projects/{project_id}/jobs/{job_id}`. Its DAO queries by both ids, so a
job id from another project returns `404` instead of leaking across projects.

### Data model

```mermaid
erDiagram
    users ||--o{ project_members : "is in"
    projects ||--o{ project_members : has
    users ||--o{ projects : created
    projects {
        int id PK
        string name
        int created_by FK "users.id"
        datetime created_at
    }
    project_members {
        int project_id PK, FK "projects.id"
        int user_id PK, FK "users.id"
        string role "owner | member"
        int added_by FK "users.id"
        datetime added_at
    }
```

- Owners are rows in `project_members` with `role = 'owner'`, not a column on
  `projects`, so a project can have more than one owner and the owner check is the same
  query as the member check.
- `created_by` records who created the project; it does not grant anything. If the
  creator is later removed, they lose access like anyone else.
- `role` is a string with a check constraint, like `users.role`.
- Primary key `(project_id, user_id)`, plus an index on `user_id` for "my projects".
- Users are never hard-deleted (`auth.md`), so the foreign keys to `users` always
  resolve.

## Parameters and validation

| Field | Rule |
|---|---|
| `name` | Trimmed, 1–100 chars. Not unique: two researchers can each have a "Pilot" project. |
| `email` (add member) | Trimmed, compared lowercase, like login. |
| `role` (add member) | `owner` or `member`. Default `member`. |
| `page`, `page_size` | Same rules as the other paginated endpoints. |

## Flow and failure handling

Removing a member checks "at least one active owner remains" and deletes in one
transaction, with the project row locked (`SELECT ... FOR UPDATE`). Without the lock,
two owners removing each other at the same time could both pass the check and leave the
project with none. The check counts committed rows only, which is why an ownership
handover adds the new owner and waits for its `201` before removing the old one.

Adding a member takes the same project-row lock before its "already a member" check
and insert. If two requests add the same user at once, the second waits for the first
to commit, then sees its row and returns `409`. Any other failure leaves nothing
changed.

Both actions check, after taking the lock, that the caller is still an owner (or an
admin). The dependency checked before the lock, and a request that held it may have
removed the caller in between.

## Non-functional requirements

- **Cost per request:** `get_project_member` runs on every project-scoped request. It
  is one primary-key lookup on `project_members`, after the user lookup
  `get_current_user` already does, plus a lookup on `projects` for an admin who is not
  a member.
- **Scale:** ~5 real users and a few dozen projects. Nothing here needs caching.
- **Logging:** log project creation, member added, member removed, with the acting
  user id and the target user id.

## Error cases

| Case | Response |
|---|---|
| Not logged in, or session invalid | `401` (from `get_current_user`) |
| Not a member and not an admin, whether or not the project exists | `403` |
| Admin opens a project id that does not exist | `404` |
| Member (not owner) adds or removes members | `403` |
| Add: no account with that email, or the account is deactivated | `404`, one message |
| Add: the user is already in the project | `409` |
| Remove: the user is not in the project | `404` |
| Remove: the last active owner | `400` |
| Invalid `name` or `role` | `422` from validation |

## Permissions

| Action | Not a member | Member | Owner | Admin |
|---|---|---|---|---|
| Create a project | yes (becomes owner) | yes | yes | yes |
| See the project in "my projects" | no | yes | yes | yes, all projects |
| Open the project, list members | no | yes | yes | yes |
| Add or remove members | no | no | yes | yes |
| Upload, run, view results (other modules) | no | yes | yes | yes |
| Delete a run (`jobs.md`) | no | only one they started | yes | yes |
| Delete datasets or the project | no | no | yes | yes (out of scope here) |

A deactivated user keeps their membership rows but cannot log in (`auth.md`), so they
have no access. If they are reactivated, their access returns. A project whose only
owner is deactivated keeps working for its members, with no automatic change; an admin
adds a new owner (see the user story above).

## Fit with `datasets-upload.md`

The datasets doc (#46) made assumptions about this module. This doc keeps them, with
one change:

| Assumption in `datasets-upload.md` | Here |
|---|---|
| Numeric project id | Same. |
| Roles: member, owner, admin | Same. Admin is the platform role, not a project role. |
| Membership checked only through `get_project_member` in `projects/dependencies.py` | Same. |
| Not a member gets `403` (open question 6) | Same: `403`, and also when the project does not exist, so the response does not reveal which ids exist. Only an admin, who may see every project, gets `404`. |
| `project_id` as a form field and a query parameter (open question 5) | **Changed:** `project_id` is in the path. The endpoints become `POST /api/projects/{project_id}/datasets` and `GET /api/projects/{project_id}/datasets`. |

Why the path: a shared dependency reads one parameter from one place. In the path it
works the same for `GET`, JSON `POST` and multipart uploads; a form field would need a
`Form()` parameter that JSON endpoints do not have, and a query parameter would make
the upload send `project_id` two different ways. The path also makes a resource's
project visible in every URL and log line.

## Reproducibility

Not a computation. Membership changes are recorded in the log lines above, and
`project_members.added_by` and `added_at` show who added each current member and when.
A removed member's row is deleted, so the history of past members is only in the logs.

## Out of scope

- Deleting a project, with its datasets, files and results (owner only, separate
  issue).
- Renaming a project.
- Changing a member's role in place. Remove and add again instead; for an ownership
  handover, add the new owner first (see the user story).
- Promoting a new owner automatically when the only owner is deactivated.
- A member leaving a project on their own.
- Email invitations; the person must already have an account (admin creates users,
  `auth.md`).
- Frontend screens are a separate issue. The member-management screen is extension 1
  in the team guide.

## Dependencies

#34 (Alembic), #35 (`users`, `get_current_user`, `require_admin`).

## Decisions

1. **Members are added by email, which reveals which emails have active accounts.**
   Any user can create a project and try emails. Accepted for this version: every
   account belongs to a lab member the admin created, and the owner needs some way to
   pick a colleague. The alternative, a user picker that lists all active users,
   reveals the same thing. An unknown and a deactivated email get the same `404`, so
   deactivation is not revealed.
2. **Creating a project does not make you its owner forever.** Ownership comes only
   from `project_members`; `created_by` is a record, not a permission. This is what
   lets an owner hand the project over and then leave.
