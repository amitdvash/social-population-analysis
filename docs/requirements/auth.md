# Requirements: authentication and user administration

Module: `backend/src/accounts/`. User stories in Given/When/Then, per
`docs/team-guide.md`'s requirements-doc template. Projects, project membership and
per-project permissions are a separate feature with their own requirements doc.

Decisions already taken in `docs/team-guide.md` and not reopened here:
- No self-registration. Only an admin creates users.
- Login issues a JWT stored in a protected cookie. Passwords hashed with pwdlib.
- Two platform roles: `admin` (sees and manages everything) and `user`.

## Summary

**As a lab researcher**, I want a personal account on the platform, so that my
datasets and runs are mine and only people I allow can see them.

**As the lab admin**, I want to control who has access, so that lab data never
reaches anyone outside the people I approved.

## User stories

### Login and logout

**Given** I have an active account
**When** I submit my email and correct password
**Then** I am logged in: the response sets the session cookie and returns my
profile (id, email, full name, role, `must_change_password`).

**Given** I submit a wrong password, an unknown email, or the email of a
deactivated account
**When** I try to log in
**Then** I get the same `401` with the same message in all three cases, so the
response does not reveal which emails exist.

**Given** I am logged in
**When** I log out
**Then** the session cookie is cleared, and requests without it get `401`.

**Given** my session is older than its lifetime
**When** I make any request
**Then** I get `401` and have to log in again. Background jobs I started keep
running: they belong to my user and project, not to the session, and their status
and results are there after I log in again. Only a request in flight at the moment
of expiry (for example an upload) fails and has to be repeated.

### Current user

**Given** I am logged in
**When** I request my profile
**Then** I get my id, email, full name, role and `must_change_password`.

### First login and changing my password

**Given** an admin created my account with a temporary password
**When** I log in for the first time
**Then** login succeeds but `must_change_password` is `true`, and every endpoint
except "change password", "my profile" and "logout" returns `403` until I change it.

**Given** I am logged in
**When** I submit my current password and a new valid password
**Then** the password is replaced, `must_change_password` becomes `false`, all my
other sessions stop working, and the current one stays logged in.

**Given** I submit a wrong current password, or a new password that fails the
password rules
**When** I try to change my password
**Then** I get `400` with the reason, and nothing changes.

### Forgot password (email)

**Given** I forgot my password
**When** I submit my email on the "forgot password" form
**Then** I always get the same success response, whether or not the email exists.
If it belongs to an active account, I receive an email with a reset link.

**Given** I received a reset link less than 1 hour ago and have not used it
**When** I open it and submit a new valid password
**Then** the password is replaced, the link stops working, all my existing sessions
stop working, and I can log in with the new password.

**Given** the reset link is expired, already used, or was superseded by a newer one
**When** I try to use it
**Then** I get `400` "invalid or expired link", and nothing changes.

### Personal LLM API keys

**Given** the installation allows an LLM provider that needs an API key (`LLM_PROVIDERS`)
**When** I open Settings › LLM account
**Then** I see every such provider, each with my own key masked (`••••3f9a`) or no key.

**Given** I am logged in
**When** I save a key for a provider
**Then** it is stored encrypted and replaces the key I had for that provider. My keys for
other providers do not change, and the full key is never shown again.

**Given** I saved a key
**When** I remove it
**Then** it is deleted, and my keys for other providers do not change. A run that uses it stops
before its next author, keeps what it finished, and says that the key is missing (#241).

**Given** I start a run on a provider that needs a key, or resume one, also someone else's
**When** it runs
**Then** it uses my key until it ends or someone else resumes it. Without a key it does not
start or resume, and I am told to add one here.

**Given** the installation allows an outside LLM provider
**When** I open Settings › LLM account
**Then** I see its models in groups: on from the start, turned off by me, turned on by me, and the
rest, each with its price and context size when the provider tells them (#261). The models on the
platform's own server have a card of their own.

**Given** the same
**When** I turn a model on or off, also one that is on from the start
**Then** only my own list changes, and I can change it back. A model the provider does not offer in a form a run can use, or
one of a provider that is not allowed, is refused. Runs that used a model I turned off stay, with
its name.

**Given** I am any other user, or an admin
**When** I use the platform
**Then** I cannot see, change or use someone else's key, and I cannot see whether they have
one.

**Given** the server's `API_KEYS_SECRET` was lost or changed
**When** a saved key is needed
**Then** I am told to enter it again. Nothing else is lost.

### Admin: managing users

**Given** I am an admin
**When** I create a user with email, full name, role and a temporary password
**Then** the user exists with `must_change_password = true`. I pass the temporary
password to them myself.

**Given** I am an admin
**When** I create a user with an email that already exists (case-insensitive)
**Then** I get `409`, and no user is created.

**Given** I am an admin
**When** I list users
**Then** I see the active users with email, full name, role, status, created date
and last login, ordered by id. Deactivated users are hidden unless I ask for them
(`include_inactive=true`). The list is paginated with `Page[T]`.

**Given** I am an admin
**When** I edit a user's email, full name or role
**Then** the change is saved and applies from the user's next request. A new email
that already belongs to another user (case-insensitive) returns `409`.

**Given** I am an admin
**When** I deactivate a user
**Then** their existing sessions stop working on their next request, and they
cannot log in or reset their password. Their data stays in place.

**Given** I am an admin
**When** I reactivate a deactivated user
**Then** they can log in again with their existing password.

**Given** I am an admin
**When** I reset a user's password to a new temporary password
**Then** their existing sessions stop working, and `must_change_password` is `true`.
This is the fallback when email does not work.

**Given** I am the only active admin
**When** I try to deactivate myself or change my own role to `user`
**Then** I get `400`, so the platform is never left without an admin.

**Given** I am a `user`, not an admin
**When** I call any admin endpoint
**Then** I get `403`.

### First admin

**Given** a fresh deployment with no users
**When** the operator runs a CLI command on the server with an email and full name
**Then** an admin account is created, the command prompts for the password without
echoing it, and the password never appears in shell history or logs. If the email
already exists, the command fails and changes nothing.

## Input and output

### Endpoints

All under `/api/auth`, `/api/llm-keys`, `/api/llm-models` and `/api/admin/users`. JSON in and out, errors in the shared
`ErrorResponse` shape.

| Method | Path | Who | Body | Success |
|---|---|---|---|---|
| POST | `/api/auth/login` | anyone | `email`, `password` | `200` + cookie + profile |
| POST | `/api/auth/logout` | logged in | none | `204`, cookie cleared |
| GET | `/api/auth/me` | logged in | none | `200` profile |
| POST | `/api/auth/change-password` | logged in | `current_password`, `new_password` | `204` |
| POST | `/api/auth/forgot-password` | anyone | `email` | `202`, always |
| POST | `/api/auth/reset-password` | anyone | `token`, `new_password` | `204` |
| GET | `/api/llm-keys` | logged in, own keys | none | `200` list of `provider`, `label`, `masked_key` (or null) |
| PUT | `/api/llm-keys/{provider}` | logged in, own key | `api_key` | `200` the same fields for this provider |
| DELETE | `/api/llm-keys/{provider}` | logged in, own key | none | `204`, also when none was saved |
| GET | `/api/llm-keys/{provider}/usage` | logged in, own key | none | `200` what the provider reports is left on my account, or `409` without a key or with a rejected one |
| GET | `/api/llm-models/{provider}` | logged in | none | `200` the provider's models and why its own list could not be read, if it could not |
| POST | `/api/llm-models` | logged in, own list | `provider`, `model` | `204`, also when it is on already |
| DELETE | `/api/llm-models` | logged in, own list | query: `provider`, `model` | `204`, also when it is not on |
| GET | `/api/admin/users` | admin | query: `page`, `page_size`, `include_inactive` | `200` `Page[UserOut]` |
| POST | `/api/admin/users` | admin | `email`, `full_name`, `role`, `temporary_password` | `201` `UserOut` |
| PATCH | `/api/admin/users/{id}` | admin | any of `email`, `full_name`, `role`, `is_active` | `200` `UserOut` |
| POST | `/api/admin/users/{id}/reset-password` | admin | `temporary_password` | `204` |

`UserOut`: `id`, `email`, `full_name`, `role`, `is_active`, `must_change_password`,
`created_at`, `last_login_at`. Never a password hash or a token.

### Data model

```mermaid
erDiagram
    users ||--o{ password_reset_tokens : has
    users ||--o{ llm_api_keys : has
    users ||--o{ added_llm_models : has
    users {
        int id PK
        string email UK "stored lowercase"
        string full_name
        string password_hash
        string role "admin | user"
        bool is_active
        bool must_change_password
        int token_version "bumped to invalidate sessions"
        datetime created_at
        datetime last_login_at "nullable"
    }
    password_reset_tokens {
        int id PK
        int user_id FK
        string token_hash UK "never the raw token"
        datetime expires_at
        datetime used_at "nullable"
        datetime created_at
    }
    llm_api_keys {
        int user_id PK, FK
        string provider PK
        bytes encrypted_key "nonce + AES-256-GCM ciphertext"
        string last_characters "for the mask; empty for a short key"
    }
    added_llm_models {
        int user_id PK, FK
        string provider PK
        string model PK
        string label "the provider's name for it when it was turned on"
    }
```

### Session token

- JWT signed with HS256 and a secret from `JWT_SECRET`. Claims: `sub` (user id),
  `ver` (`token_version`), `exp`.
- Cookie: `HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/api`. `Secure` comes from
  `SESSION_COOKIE_SECURE`, which defaults to `true`; `.env.example` sets it to
  `false` because local development runs over plain HTTP, where browsers drop
  `Secure` cookies.
- Every authenticated request loads the user from the database and rejects the
  token if the user is inactive or `ver` differs from `token_version`. This is how
  logout-everywhere, deactivation and password changes take effect immediately
  without a token blocklist.

## Parameters and validation

| Field | Rule |
|---|---|
| `email` | Valid email format, trimmed, stored and compared lowercase, max 254 chars. |
| `full_name` | Trimmed, 1–100 chars. |
| `password` (any new one) | 10–128 chars of printable ASCII only (0x20–0x7E: English letters, digits, symbols, space), everywhere a new password is set: password change, reset link, admin temporary password, first-admin CLI. Reason: a password saved on the Hebrew keyboard layout cannot be typed on the English one. Login accepts every existing password. No other composition rules (upper/digit/symbol), per current NIST guidance; length matters more. Must differ from the email, and on a password change from the current password, so the forced change of a temporary password cannot keep it. |
| `role` | `admin` or `user`. |
| LLM `api_key` | Trimmed, 1–512 printable ASCII characters without spaces. Not checked with the provider. The mask shows the last 4 characters of a key of 16 or more, and none of a shorter one. |
| Session lifetime | 12 hours from login, fixed (no sliding renewal). Decided for this version. |
| Reset link lifetime | 1 hour, single use. Requesting a new link invalidates older unused ones. |
| Reset token | 32 random bytes (`secrets.token_urlsafe`). Only its SHA-256 hash is stored. |

## Non-functional requirements

- **Scale:** up to ~5 real users and 100 concurrent sessions (per the team guide).
  The per-request user lookup is one indexed primary-key query; this is negligible.
- **Login cost:** password hashing is deliberately slow (pwdlib's Argon2 default,
  roughly 50–100 ms). Acceptable for login; never hash on other requests.
- **No account enumeration by timing:** when the email does not exist or the user
  is inactive, login still verifies the password against a fixed dummy hash, so all
  failed logins take about as long as a wrong password for a real account. The same
  generic `401` alone is not enough, because the response time would give it away.
- **Brute force:** nginx limits `/api/auth/login`, `/api/auth/change-password`,
  `/api/auth/forgot-password` and `/api/auth/reset-password` to about 5 requests per
  minute per IP, in one shared budget. Change-password is included because it checks the
  current password: with a stolen session cookie it would otherwise allow unlimited
  guesses. There is no per-account throttle or lockout, because both let anyone lock out a
  known researcher. So guessing spread over many IPs against one account is an accepted
  risk, limited by the 10-character password minimum, by accounts being created only by
  admins, and by logging every failed login with its user id and IP.
- **CSRF:** `SameSite=Lax` plus a JSON-only API covers the cross-site form case.
  The frontend is served from the same origin through nginx, so no CORS is enabled.
- **Secrets:** `JWT_SECRET` and SMTP credentials come from environment variables,
  added to `.env.example` with local-only placeholders. Changing `JWT_SECRET` logs
  everyone out, which is the emergency "revoke all sessions" switch.
- **LLM API keys:** encrypted with AES-256-GCM and a key derived from `API_KEYS_SECRET`,
  which is separate from `JWT_SECRET` so that logging everyone out does not lose the keys.
  The user id and the provider are authenticated with each key, so a row copied to another
  user or provider does not decrypt. A key never appears in a log, an error or job params.
- **Logging:** log logins, failed logins, password changes, resets, saved and
  removed LLM API keys (the provider only) and every admin action, with user id and client
  IP. Never log passwords, tokens, reset links or API keys.
- **Client IP behind nginx:** every request reaches the API from nginx, so uvicorn
  runs with `--proxy-headers --forwarded-allow-ips='*'` to take the client IP from
  `X-Forwarded-For`. Trusting any forwarder is safe here because the API port is
  bound to `127.0.0.1` and only nginx can reach it.

## Error cases

| Case | Response |
|---|---|
| Wrong password / unknown email / deactivated account at login | `401`, one generic message |
| Missing, invalid or expired session cookie | `401` |
| Token valid but user deactivated or `token_version` changed | `401` |
| `must_change_password` is true and the endpoint is not allowed | `403` with a code the frontend uses to redirect to "change password" |
| Non-admin on an admin endpoint | `403` |
| Duplicate email on create or edit | `409` |
| Invalid field (email format, password length, role) | `422` from validation |
| Wrong current password on change | `400` |
| Invalid, expired, used or superseded reset token | `400`, one generic message |
| LLM API key that breaks the rules | `400` with the reason, never the value |
| Turning on an LLM model the provider does not offer | `422` |
| Unknown LLM provider, or one the installation does not allow / one that needs no key | `404` / `400` |
| Saved LLM API key does not decrypt | `409`, asking to enter it again |
| Last active admin demotes or deactivates themselves | `400` |
| Admin targets a user id that does not exist | `404` |
| SMTP unreachable when sending a reset email | The request still returns `202` (no information leak); the failure is logged as an error. The admin reset is the fallback. |

## Permissions

| Action | Anyone | `user` | `admin` |
|---|---|---|---|
| Log in, forgot/reset password | yes | yes | yes |
| See and change own profile password, log out | — | yes | yes |
| See (masked), save and remove own LLM API keys | — | yes | yes |
| See or change another user's LLM API keys | — | no | no |
| List, create, edit, deactivate users, reset their passwords | — | no | yes |

Implemented once as FastAPI dependencies in `accounts/dependencies.py`:
`get_current_user` (valid session, active, current `token_version`, password
already changed unless the endpoint opts out) and `require_admin`.

## Reproducibility and audit

Not a computation, so nothing to reproduce. What is kept: `created_at` and
`last_login_at` on each user, and the log lines above for every security-relevant
event. Users are never hard-deleted, so jobs and datasets that reference them keep
a valid owner.

## Out of scope

- Self-registration and email invitations.
- Projects, project membership and per-project roles (separate doc).
- Login via university SSO, Google, or any external identity provider.
- Two-factor authentication.
- Users editing their own email or name (admin does it).
- Frontend screens. This doc covers the API; the React screens come in sprint 3.

## Dependencies and open questions

1. **Alembic is not set up yet** (#34). The `users` table is the first migration,
   so Alembic has to land before this feature.
2. **Sending email.** Checked on the server (23/11/2026): outbound ports 587 and
   465 to `smtp.gmail.com` are open, so reset emails can go through a dedicated
   Gmail account for the project with an app password, without university IT.
   Until that account exists, the admin reset is the working path, and the email
   flow ships disabled (`SMTP_HOST` empty means "forgot password" returns `202`
   and logs a warning).
