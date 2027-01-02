# Server setup

A production server runs `docker-compose.yml` + `docker-compose.prod.yml`. nginx is the only
service exposed to the network; Postgres and the API listen on `127.0.0.1` only.
`<SITE_DOMAIN>` below is your site's domain. This file is for any installation: notes about
one particular server do not go here ("Public repository" in [`AGENTS.md`](../AGENTS.md)).

All commands below run on the server from the repository root. To install on a new machine,
follow [`docs/deployment.md`](../docs/deployment.md); this file is for operating a server
that exists.

## Start or update the stack

`docker-compose.prod.yml` sets `ENVIRONMENT=production` on the `api` and the workers.
The `api` refuses to start with any public value from `.env.example`. Before the first
deploy, the server's `.env` needs:

- `JWT_SECRET`: generate it once with `openssl rand -base64 48` and keep it out of
  git. Changing it later logs everyone out.
- `API_KEYS_SECRET`: encrypts the LLM API keys that users save. Generate it once; a server
  from before this setting adds it with the command below, and `deploy.sh` refuses to run
  without it. Never change it: the saved keys could no longer be read, and users would have to
  enter them again (nothing else is lost). A database dump does not contain it, so keep a copy
  of `.env` too.

      printf '\nAPI_KEYS_SECRET=%s\n' "$(openssl rand -hex 48)" >> .env

- `POSTGRES_PASSWORD`: not the `.env.example` value (`dev`); `deploy.sh` refuses it.
  Postgres reads this variable only when its volume is first created, so on an existing
  database change the password inside Postgres first, then put the same value in `.env`:

      docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db \
          psql -U <POSTGRES_USER> -d <POSTGRES_DB> -c "\password <POSTGRES_USER>"

  `\password` prompts for the new password, so it stays out of shell history.
- `POSTGRES_APP_USER` and `POSTGRES_APP_PASSWORD`: the role api and the workers connect
  as (below). Generate the password with `openssl rand -hex 32`.
- The settings in Server settings, below.

The backend containers (`api` and the workers) run as the unprivileged user `app`
(uid and gid 1000, set in `backend/Dockerfile`), not as root, so a compromised app cannot
change the container's own files. They write only to `data/` and, from `worker-heavy`,
`models/`, which are bind mounts from the repository directory. Once, before the first
deploy of this version, and again if `data/` is ever created by root (Docker creates a
missing mount directory as root), make it theirs:

    sudo chown -R 1000:1000 data

`deploy.sh` checks the owner of `data/` and `models/` (Emotion models, below) and of
everything inside them, and stops before starting anything if one is wrong. Run the
`chown` before the first deploy of this version: that deploy still runs the old
`deploy.sh` (bash keeps reading the file it loaded before `git pull` replaced it), so the
check applies only from the next one.

Then deploy with the script, which runs from any directory:

    ./infra/deploy.sh

It runs `git pull` (skipped on a checkout that tracks no branch), then `docker compose -f docker-compose.yml -f docker-compose.prod.yml
up -d --build --wait`, then `docker image prune -f`, which removes the untagged images each build
leaves behind (tagged images such as `postgres` and `redis` stay), and
`docker builder prune -f --filter until=168h`, which removes build cache older than a
week.

Base images are pinned to exact versions (`backend/Dockerfile`, `frontend/Dockerfile`,
`docker-compose.yml`), so a rebuild never changes them. This also means they get no
security fixes by themselves: raise the pins from time to time, rebuild, and read the CI
result. Postgres stays on major 18: its data volume cannot be opened by another major
version.

The `api` container runs `alembic upgrade head` before it starts uvicorn. If a
migration fails, the container exits and keeps restarting, so nginx returns 502 until
the migration is fixed; new code never runs against an old schema. Check the reason
with `docker compose logs api`.

Each worker imports the app before it starts taking jobs. If the import fails (a setting
refused in production, broken shared job code), the container exits and keeps restarting, its
healthcheck never passes, and `deploy.sh` stops with an error. The site stays up, and queued
jobs wait in Redis. A job type's own code loads only when a job runs, so a broken import
there passes the deploy and its jobs end as `failed`. The reason is in the worker's log:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml logs --tail=50 worker-light worker-heavy

To check this by hand, on a development machine with the stack running, give one worker a
setting that fails validation, in a file `bad-worker.yml`:

    services:
      worker-heavy:
        environment:
          JWT_SECRET: short

Starting it must fail with a non-zero exit code, and `ps` must not show it as healthy. The
last command puts the normal worker back; then delete the file:

    docker compose -f docker-compose.yml -f docker-compose.override.yml -f bad-worker.yml up -d --wait worker-heavy
    docker compose ps -a worker-heavy
    docker compose up -d --wait worker-heavy

nginx is (re)started only after the `api` healthcheck passes. A deploy that changes the
frontend removes the old nginx container first, so if the `api` never becomes healthy (a
failed migration, or one longer than about 3.5 minutes), the new nginx is never started
and the whole site is down: no 502 page, no redirect from port 80. `deploy.sh` ends with
an error and the uptime monitor alerts. nginx stays down even after the `api` recovers.
To recover, read the reason, fix it and deploy again:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml logs api
    ./infra/deploy.sh

To bring the page back meanwhile, start nginx without waiting for the `api`:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --no-deps nginx

## Server settings

Everything that differs from one server to another is in `.env`, and
`docker-compose.prod.yml` refuses to start without it (`deploy.sh` checks it first, with
a message naming what is missing). `.env.example` describes each variable.

| Variable | What |
| --- | --- |
| `SITE_DOMAIN` | The site's domain: nginx's server name and redirect, and `PUBLIC_BASE_URL` (`https://` + it) |
| `TLS_CERT_MODE` | `letsencrypt` or `own` (HTTPS certificate, below) |
| `LETSENCRYPT_EMAIL` | `letsencrypt` only: the contact address of the Let's Encrypt account |
| `TLS_CERT_DIR` | `own` only (`deploy.sh` refuses it with `letsencrypt`): the host directory with the certificate, mounted whole |
| `TLS_CERT_FILE` | `own` only: the full chain, relative to `TLS_CERT_DIR` |
| `TLS_KEY_FILE` | `own` only: the private key, relative to `TLS_CERT_DIR` |
| `LIGHT_WORKERS` | Light-queue workers |
| `HEAVY_WORKERS` | Heavy-queue workers |
| `HEAVY_WORKER_MEM_LIMIT` | Memory limit of each heavy worker, so the models never take what the API and the database need |
| `OMP_NUM_THREADS` | Inference threads of each heavy worker, leaving cores for the API and the database |
| `CPU_SET` | Optional: the cores that all the services may use, such as `0-7`. Empty for every core |
| `OLLAMA_NUM_THREADS` | Optional: threads of the local model. Needed with `CPU_SET`, because Ollama counts every core of the machine. `0`: Ollama chooses |
| `OLLAMA_GPU` | Optional: `yes` gives the local model the machine's NVIDIA GPUs (`docker-compose.gpu.yml`) |
| `OLLAMA_NUM_PARALLEL` | Optional, `1` by default: requests the local model answers at the same time, for all runs together |
| `POSTGRES_MAX_CONNECTIONS` | Optional, `100` by default: connections the database accepts. Each running job holds up to three |
| `UPDATE_CHANNEL` | Optional, `releases` by default: what `./setup.sh` updates to, or `main` (Installer, below). With `main` the site does not announce new versions |
| `LLM_MODELS` | The local models researchers can choose, a JSON list on one line in single quotes, such as `'[{"provider":"ollama","model":"llama3.1:8b","label":"Llama 3.1 8B (local)"}]'` (Local LLM, below) |
| `LLM_PROVIDERS` | The outside LLM providers users may send posts to, separated by commas; empty allows none (Outside LLM providers, below) |
| `LLM_PARALLEL_REQUESTS` | Requests one run may have at an outside provider at the same time, 8 by default (Outside LLM providers, below) |
| `OLLAMA_MEM_LIMIT` | Memory limit of the `ollama` container |

`./setup.sh` decides the worker values, `CPU_SET`, the `OLLAMA_GPU`, `OLLAMA_NUM_*` values and `POSTGRES_MAX_CONNECTIONS` from the machine, the share of it that the
owner lets the system use, and what each part needs. `infra/sizing.sh` holds the calculation, and
[ADR 0007](../docs/adr/resource-sizing.md) explains it, with the values for several machines. To
see them for any machine, without changing anything (cores, memory in GiB, the local model's
memory or 0, share, people, the GPU's free memory or 0, how many local models):

    bash infra/sizing.sh 64 256 7 most 5 24 1

To change them, run `./setup.sh resize`: when the machine grew, or to give the system more or less
of it. It shows what changes, asks before it writes `.env` (the old file stays in
`.env.before-resize`, with the same secrets), and asks again before it restarts the services. A
normal update never changes a size. It also works on a server whose `.env` was written by hand.

They are starting values. To tune one by hand, use `docker stats`, edit it in `.env` and deploy. The
next resize replaces it, after showing it.

## Installer

`./setup.sh` at the repository root installs the whole system on a new machine and
updates it later (#198). The guide for whoever installs it is
[`docs/deployment.md`](../docs/deployment.md); this section is what a maintainer needs.
Its first run asks the mode, the owner's settings and the first
admin, checks the machine, writes `.env` with generated passwords and secrets, and starts
everything; a later run asks nothing, keeps `.env` (adding `API_KEYS_SECRET` when an older
installation lacks it), moves the code to the newest version and starts again.

A version is a tag such as `v1.2.0`, which publishing a GitHub release creates (`docs/team-guide.md`,
"Releasing a version"). `UPDATE_CHANNEL` in `.env` chooses what `./setup.sh` updates to:
`releases`, the default, or `main`, every change on the branch. `deploy.sh` on its own ignores it
and follows the checkout's branch. A server that is deployed with `deploy.sh` from `main` sets
`UPDATE_CHANNEL=main` too, so that the site does not tell its admins to run `./setup.sh`.

It refuses a first run in a folder that already has a database volume or files in
`data/`: a new `.env` would hold new passwords, which that database refuses. The fix is to
put the old `.env` back.

- Server mode writes the settings above and deploys with `infra/deploy.sh`, telling it
  not to pull again (`SKIP_GIT_PULL=1`).
- Local mode runs `docker-compose.yml` with `docker-compose.local.yml`, not the
  development override: the built images, with nginx serving the site over plain HTTP at
  `http://localhost:<LOCAL_PORT>` (`infra/nginx/local.conf`), published on `127.0.0.1`
  only; the API and Postgres ports are not published. Like production, containers restart
  when Docker starts and logs are capped. It needs Compose 2.24 (`!reset`). Its `.env`
  sets `ENVIRONMENT=development` and `SESSION_COOKIE_SECURE=false`: without HTTPS a Secure
  cookie protects nothing, and a plain one works in every browser.
- Both modes ask whether to run the local model (Local LLM, below), recommending yes when the
  memory holds the minimum of every part with it. No writes `LLM_MODELS='[]'`, so the `ollama` service does not run
  and questionnaires have only the outside providers, if any.
- Both modes ask which outside LLM providers to allow, none by default (Outside LLM
  providers, below). An update asks nothing, so an older installation keeps none.
- Server mode offers the nightly backup (Backups, below) and does its "Install, once"
  steps: a first run of `infra/backup-db.sh`, then the crontab line, unless the line is
  already there. A later run only reports whether it is scheduled.

It recognises its own `.env` by `SETUP_MODE`. An older `.env`, written before the installer or
by hand, needs `SETUP_MODE=server` (or `local`) added before `./setup.sh` runs with it.

Every `docker compose` command with `docker-compose.prod.yml` reads them, including the
nightly backup (`infra/backup-db.sh`, Backups below): with one missing, the backup fails
with the same message as the deploy, and its log says which.

## Local development

`docker compose up` also runs the backend as uid 1000, and mounts `./data` and the source
read-write from your checkout. On macOS and Windows (Docker Desktop) file ownership is
mapped and nothing needs doing. On Linux, run `mkdir -p data models` before the first
`docker compose up`: `data/` and `models/` are gitignored, so they do not exist in a fresh
clone, and Docker would create them owned by root. With uid 1000, normally your own user, that is
enough. If your uid is different, or `data/` was created by an older root container, run
`sudo chown -R 1000:1000 data` once. Without it uploads fail with a permission error. The
source mount is only read (reload and workers read it), and Python skips writing
`__pycache__` into it when it cannot.

## Database roles

Postgres has two login roles:

- `POSTGRES_USER`: the superuser Postgres creates with a new volume. Only Postgres's init
  and maintenance by hand (`psql`, restores) use it; the app never does.
- `POSTGRES_APP_USER`: api and the workers. It owns the database and its tables, so the
  `api` runs the migrations as this role, but it cannot create databases or roles, run
  programs on the server (`COPY ... TO PROGRAM`) or read its files. In production the app
  refuses to start as a superuser or as a member of a role that can run programs or
  read and write files on the server. Compose blanks `POSTGRES_USER` and `POSTGRES_PASSWORD`
  in the app's containers, so code running there cannot read the superuser's password.

On a new volume, `infra/db/create-app-role.sh` creates the app role from `.env`. Postgres
runs it only when the volume is empty, so on an existing database run it once by hand,
before deploying the code that connects as the app role:

1. Add `POSTGRES_APP_USER` and `POSTGRES_APP_PASSWORD` to `.env`.
2. Pull the new code and recreate `db`, so it gets those variables and the script. This
   restarts Postgres, so do it when no job is running: a running job fails, and the api
   reconnects on its own. `--wait` returns once Postgres accepts connections:

       git pull
       docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --wait db

3. Run the script:

       docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db \
           sh /docker-entrypoint-initdb.d/create-app-role.sh

   It creates the role if it is missing, sets its password from `.env`, and makes it the
   owner of the database and of every table, sequence and view in `public`, including
   `alembic_version`. The password is read from the container's environment, so it stays
   out of the shell history and the process list, and the script keeps it out of the
   Postgres log if the statement fails. Running it again changes nothing, so it is also
   how to change the app's password: edit `.env`, then repeat steps 2 and 3 and
   `./infra/deploy.sh`.
4. Deploy with `./infra/deploy.sh`.

If the deploy runs before step 3, the role does not exist yet: the `api` restarts in a
loop, its log shows `password authentication failed for user "<POSTGRES_APP_USER>"`, and
the site returns 502. No data is touched. To recover, run step 3, then `./infra/deploy.sh`
again.

To check, every table should be owned by the app role:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db \
        sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'

## Frontend

`nginx` is built from `frontend/Dockerfile`: a Node build stage runs `npm ci` and
`npm run build`, and the `dist/` output is copied into the nginx image. So the same
`up -d --build` builds and deploys the page; there is no build step on the server. The
first build downloads the npm packages and takes longer, later ones reuse the cache
unless `package-lock.json` changes.

nginx serves the page at `/` and falls back to `index.html` for client-side routes such
as `/projects/123`. `/api/` still goes to the API. Files under `/assets/` are named by
their content hash and cached for a year; `index.html` is sent with `no-cache`, so a
deploy shows up on the next load. A missing file under `/assets/` is a 404, not the
page. The page calls `/api` on its own origin, so `VITE_API_URL` stays empty.

The security headers, including the Content-Security-Policy, are in
`infra/nginx/security-headers.conf`, mounted into the container and included in every
place that sets its own `add_header`. Add a new header there, not in a location. The CSP
allows only the site's own scripts, styles, fonts and API, plus the inline `<style>` tags
that MUI injects; a new external source (a CDN, an analytics script) must be added to it,
or the browser blocks it.

nginx gzips the page and its JS, CSS and SVG files, never `/api/` responses: compressing a
response that holds a secret can leak it through the response size (BREACH).

## Operations

Status of every service (state, health, restarts):

    docker compose -f docker-compose.yml -f docker-compose.prod.yml ps

Logs of one service, following new lines (`api`, `worker-light`, `worker-heavy`, `nginx`,
`db`, `redis`):

    docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f --tail=200 <service>

Each container keeps at most 5 log files of 10 MB; older lines are deleted.

Restart one service, for example after changing `.env` (a restart does not reread
`.env`; `up -d` recreates the container with the new values):

    docker compose -f docker-compose.yml -f docker-compose.prod.yml restart <service>
    docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d <service>

Disk: free space on the server, and how much of it Docker's images, containers and
volumes take:

    df -h
    docker system df

## Monitoring

A server cannot report its own outage: if it is down, nothing on it runs to send the
alert. So an external uptime monitor checks the site from outside. Any such service works,
for example UptimeRobot. Set up two monitors, each checking hourly and alerting your team by
email:

- `https://<SITE_DOMAIN>/api/health`: the site is down. It passes only
  when nginx and the API both answer.
- `https://<SITE_DOMAIN>/api/health/disk`: the disk is low. It returns
  503 when the disk that holds `data/` has less than 20 GB free, room for two maximum
  uploads. Then check `df -h` and `docker system df` (above) and free space.

The disk check measures only the partition that holds `data/`. Logs, images, build cache
and the Postgres and Redis volumes live under `/var/lib/docker`, so the check covers them
only if that is the same partition. To confirm, compare the "Mounted on" column of:

    df -h /var/lib/docker data

Both are unauthenticated and never return sizes or paths; the disk check answers 503
with the error code `disk_low`.

## Backups

Two things protect the server's data.

**Snapshots of the host**, if your host or cloud provider takes them. They usually cover the
whole machine: the database, `data/` (uploaded datasets and results), Redis, `models/`,
`.env`, the certificates and the dumps. Find out how often they are taken, how long they are
kept and who can restore them, and write it down where your team can find it. Use them when
the disk is lost, the machine is broken or a file is gone. After a restore, check that the
site is up (`https://<SITE_DOMAIN>/api/health`), that `.env` and the certificate files are
there, and that the database has the expected data. If it does not start or is damaged,
restore it from a dump (below).

**The nightly dump** covers the database only, so a mistake made inside the app (a bad
migration, a wrong deletion) can be undone without a snapshot. `infra/backup-db.sh` writes
`~/backups/postgres/<db>-YYYY-MM-DD.dump` in the home of the user who runs it and keeps 7
days. A second run on the same day replaces that day's dump. A failed run leaves the older
dumps as they are. Nothing sends an alert yet, so check the log from time to time.

### Install, once

Run it by hand as the user who deploys (who must be able to run docker without `sudo`, as
for deploys). This also creates the folder that the log goes into:

    ./infra/backup-db.sh

Then run `crontab -e` as the same user and add this line, with the repository's full path.
It runs every night at 03:00:

    0 3 * * * /path/to/social-population-analysis/infra/backup-db.sh >> $HOME/backups/postgres/backup.log 2>&1

To check that it ran (one `backup OK` line and one file per night):

    tail -n 20 ~/backups/postgres/backup.log
    ls -lh ~/backups/postgres

### Test a restore

This restores a dump into a temporary database and leaves the live one alone. Run it once
after installing. Make a fresh dump first, so the counts can match:

    ./infra/backup-db.sh
    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db \
        sh -c 'createdb -U "$POSTGRES_USER" restore_check'
    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db \
        sh -c 'pg_restore --exit-on-error -U "$POSTGRES_USER" -d restore_check' \
        < ~/backups/postgres/<file>.dump

Compare the row counts of the live database and the restored one. They should be equal,
unless someone used the site in between:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db sh -c '
        for db in "$POSTGRES_DB" restore_check; do
            echo "== $db"
            psql -U "$POSTGRES_USER" -d "$db" -c "SELECT
                (SELECT count(*) FROM users) AS users,
                (SELECT count(*) FROM projects) AS projects,
                (SELECT count(*) FROM datasets) AS datasets,
                (SELECT count(*) FROM jobs) AS jobs"
        done'

Then drop the temporary database:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db \
        sh -c 'dropdb -U "$POSTGRES_USER" restore_check'

### Restore the database

This replaces the whole database with the dump: everything written after it is lost.

1. Choose the dump from before the mistake and copy it to a name that the nightly run never
   deletes, so it cannot disappear while you investigate. Do not run `backup-db.sh` now: it
   would replace today's dump with the damaged data.

       cp ~/backups/postgres/<file>.dump ~/backups/postgres/keep-<file>.dump
2. Stop everything that uses the database, and close any open `psql`:

       docker compose -f docker-compose.yml -f docker-compose.prod.yml stop api worker-light worker-heavy

3. Keep the current state too, in case the dump turns out to be the wrong one. The time in
   the name keeps a second attempt from overwriting it:

       docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db \
           sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
           > ~/backups/postgres/before-restore-$(date +%F-%H%M).dump

4. Restore. `--create` with `--clean` drops the database and creates it again, so tables
   added after the dump (by a bad migration) do not stay behind. Owners are part of the
   dump, so the app role still owns the database and its tables:

       docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db \
           sh -c 'pg_restore --clean --if-exists --create --exit-on-error -U "$POSTGRES_USER" -d postgres' \
           < ~/backups/postgres/keep-<file>.dump

5. Move aside the results of jobs newer than the dump. The restored database gives their
   ids to new jobs, which would find the old `data/results/job_<id>` folders. The move runs
   in a container, so the files stay owned by uid 1000:

       last=$(docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db \
           sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT coalesce(max(id), 0) FROM jobs"')
       docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm --no-deps -T api sh -c '
           aside=/app/data/results-after-restore-$(date +%F-%H%M)
           for dir in /app/data/results/job_*; do
               if [ -d "$dir" ] && [ "${dir##*job_}" -gt "$1" ]; then
                   mkdir -p "$aside" && mv -v "$dir" "$aside/"
               fi
           done' sh "$last"

6. Start again:

       docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --wait api worker-light worker-heavy

   The `api` runs the migrations when it starts. To undo a bad migration, first revert it
   on `main`, and instead of this command run `./infra/deploy.sh`. Otherwise the same
   migration runs again.

The database dump and `data/` are from different times. After restoring only the database,
some dataset or result rows may point to files that are missing, and some files may have
no row. If the files are needed too, restore them from a snapshot of the host, if there is one.

When you are done, delete the `keep-` and `before-restore-` dumps and the
`data/results-after-restore-*` folder: nothing deletes them automatically.

## Features

Questionnaires, emotions, topic modeling, password reset by email and the new version notice
are optional features (#196). An admin turns each on or off in Admin › Features, and the state is kept in the
database, not in `.env`. A feature that is off is hidden from the site, its endpoints answer 404 and
its runs cannot start; its data stays, and turning it back on brings everything back.
Services keep running either way. A new installation starts with every feature off except the
new version notice, which asks GitHub for the newest version at most once an hour; the
migration that added them kept every feature on for installations that already had users.

The same from the server, for example from an installer:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api \
        uv run --no-sync python -m src.features.cli list
    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api \
        uv run --no-sync python -m src.features.cli enable emotions

A feature can be on but not ready. Its pages and past results stay available, but no new
run of it can start, and Admin › Features (and `list`) says why, for example password reset
without `SMTP_HOST` (Password reset email, below), emotions before its models are
downloaded, or questionnaires while no model can answer, e.g. while Ollama
is still downloading (Local LLM, above).

## Emotion models

The emotions module's models (`Horizon-Labs/multilingual-sentiment-base` and
`multilingual-emotions-base`, about 2.5 GB) live in `models/` in the repository
folder, as `models/<org>/<name>/<revision>/<file>`. `worker-heavy` mounts it at
`/app/models`; the API and `worker-light` do not. A snapshot of the host includes it, but
the nightly database dump does not (Backups, above): the files can always be downloaded
again.

Turning emotions on runs its setup job on the heavy queue: it downloads each missing or
changed file from Hugging Face, checks it against the repository's `SHA256SUMS`, and keeps
files that already match without any network call. Admin › Features shows its progress,
and the feature is ready once it succeeds. When a pull request changes a pinned revision,
the feature needs setup again after the deploy: Run setup in Admin › Features (or
`enable emotions` above) downloads the new files. If the job fails, the screen shows why,
and Run setup tries again. The setup waits behind an emotions run
that is already on the heavy worker.

`models/` must be owned by uid 1000, the user the backend image runs as, and `deploy.sh`
stops until it is. Files downloaded by hand before #196 belong to whoever ran the old
script, so once:

    sudo chown -R 1000:1000 models

If Hugging Face is blocked, copy the files into `models/` (same layout) from another
machine and turn the feature on: the job verifies them without downloading.
A revision that is no longer pinned stays on disk; delete its folder to free the space.

To check:

    du -sh models
    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec worker-heavy ls /app/models
    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api ls /app/models

The last one must fail: the API has no models. `git clean -x` deletes `models/` (it is
ignored by git); turn emotions on again to download them.

## Dataset upload and the session check

An upload can be up to 10 GB, and FastAPI checks the session only after it has read the
whole body. So nginx checks it first: the upload location (and the dataset list on the
same path) has an `auth_request` to `GET /api/auth/me` with the request's cookie, which
runs before nginx reads the body. Without a valid session the client gets nginx's 401
before the body is sent. If the API is down, that check fails and the upload gets a
500 instead of the usual 502. Over HTTP/2, which browsers use, up to 64 KB of the body
arrives before the 401; nginx holds it in memory and never writes it to disk. To check it
on the server over HTTP/1.1 (expect `401` and `0` bytes sent):

    head -c 100M /dev/zero > /tmp/big.bin
    curl -s --http1.1 -o /dev/null -w '%{http_code} %{size_upload}\n' \
        -F authors_file=@/tmp/big.bin -F posts_file=@/tmp/big.bin \
        https://<SITE_DOMAIN>/api/projects/1/datasets
    rm /tmp/big.bin

## Local LLM (Ollama)

A run on a local model sends no posts out of the server. The `ollama`
container (`docker-compose.yml`) answers the workers at `http://ollama:11434`. It is in
the compose profile `ollama`, which `deploy.sh` turns on when `LLM_MODELS` names a model
whose `provider` is `ollama`; a plain `up` without `--profile ollama` leaves it alone (`deploy.sh` and `setup.sh` add the profile). It
publishes no port, so nothing outside the compose network reaches it, and it needs no API
key.

There is no separate install step. On every start `infra/ollama/start.sh` checks whether
each model is already in the `ollama_data` volume, and downloads it only if it is not. So
the first deploy downloads about 5 GB (and the 3.5 GB Ollama image) and `deploy.sh` waits;
later deploys find the model and start at once.

A failed download is tried 10 times, 15 seconds apart, and continues from where it stopped.
If all of them fail, or the download takes more than 30 minutes, `deploy.sh` reports that
the deploy failed. The rest of the site still works, and the container keeps trying. Read
the `ollama` log (below); once it says `downloaded`, run `deploy.sh` again.

To see whether the model was downloaded or kept, and which models the volume holds:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml logs --tail=20 ollama
    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec ollama ollama list

To check that a worker gets an answer, and how long one takes:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T worker-light \
        uv run --no-sync python - <<'PY'
    import time
    from src.clients.llm.registry import get_provider

    start = time.monotonic()
    print(get_provider("ollama").complete(
        model="llama3.1:8b", system='Reply only with JSON: {"1": "yes"}', user="Are you there?"))
    print(f"{time.monotonic() - start:.1f}s")
    PY

The models are named in one place, `LLM_MODELS` in the server's `.env` (Server settings,
above): the API and the workers offer them, and the `ollama` container downloads those whose
`provider` is `ollama`. To change them, edit that line and deploy. The API does not start if a `provider` there is unknown
or is an outside one.
An old model stays in the volume until `ollama rm <model>` is run in the container. Until a
model is downloaded the site shows it as not ready, and no run can start on it.

The container is limited to `OLLAMA_MEM_LIMIT` of memory (`setup.sh` writes `7g`) and answers
`OLLAMA_NUM_PARALLEL` requests at a time, which all the runs share: one on the processor, and more
on a GPU that has the memory. Both are starting values, to tune on the server with `docker stats`
and `nvidia-smi`. Leave the number at 1 on the processor: two at once gave no speedup on 4 cores, and
each took twice as long. With several local models in `LLM_MODELS` the app sends one request at a
time, whatever the number, because the models may not fit in memory together.

With `OLLAMA_GPU=yes`, `deploy.sh` and `setup.sh` add `-f docker-compose.gpu.yml`. Add it by hand to
an `up` that you run yourself, or the container is recreated without the GPU. Docker needs the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).
If the container loses the GPU while it runs, its health check ends it and Docker starts it again
with the GPU. To check that the model is on the GPU, run `nvidia-smi` on the server during a questionnaire run: it
lists an Ollama process with several GB. Do not rely on `ollama ps`, which can report a GPU on a
machine without one.

It and `worker-heavy` have a low CPU weight (`cpu_shares: 256`; the other services keep the
default 1024). This reserves no cores: when the CPU is busy, the API, the database and nginx
get it first, so the site stays responsive during a long run, and when it is idle the models
use every core. To check the weight of a container (`256` for these two, `0` means the
default 1024):

    docker inspect -f '{{.HostConfig.CpuShares}}' <container>

`docker stats --no-stream` shows how much CPU each container uses, for example during a
run.

## First admin

On a fresh database, create the first admin. The command prompts for the password
without echoing it, so the password stays out of shell history:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api \
        uv run --no-sync python -m src.accounts.cli create-admin \
        --email <email> --full-name "<full name>"

It fails, and changes nothing, if a user with that email already exists.

## Password reset email (Gmail)

"Forgot password" sends its links from a Gmail account that you keep for the installation,
with an app password. It is the `password_reset_email` feature (Features, above): until `SMTP_HOST` is
set, or while the feature is off, the login page offers no "Forgot password?" link, and
the admin reset on the Admin page is the way to give someone a new password.

Create the app password (once, and again to rotate it):

1. Log in to that Gmail account. 2-Step Verification must be on (Google
   Account > Security); app passwords do not exist without it.
2. Open https://myaccount.google.com/apppasswords, create one named after the server
   (e.g. `analysis server`), and copy the 16 characters. Google shows it once.
3. Put it in the server's `.env` only, never in git, a chat or a ticket:

       SMTP_HOST=smtp.gmail.com
       SMTP_PORT=587
       SMTP_USER=<the Gmail address>
       SMTP_PASSWORD=<the app password, without spaces>

   Port 587 uses STARTTLS and 465 uses TLS from the start; the server must be able to reach
   the one you choose. The `api` never sends mail without TLS: if the server does not
   offer it, sending fails and the error is in the `api` log.
4. Recreate the `api` so it reads the new values:

       docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d api

5. Check: request a link for your own account on the login page, and look for
   `Password reset email sent to user <id>` in the `api` log. A failure is logged as
   `Password reset email to user <id> failed`, with the reason.

To rotate, create a new app password, replace `SMTP_PASSWORD`, recreate the `api`, and
then revoke the old one. To revoke (for example after a leak), delete it on the same
app passwords page; sending stops at once, until a new one is set. Changing the
account's Google password also revokes every app password.

Reset links point at `PUBLIC_BASE_URL`, which `docker-compose.prod.yml` sets to
`https://` + `SITE_DOMAIN`. They work once, for 1 hour.

## HTTPS certificate

A server always serves HTTPS: the session cookie is `Secure`, so over plain HTTP nobody
could log in. `TLS_CERT_MODE` in `.env` picks where the certificate comes from.

Either way, nginx (`infra/nginx/tls.sh`, run when the container starts) points at the
certificate, enables the HTTPS server only once the certificate exists, and then checks
the files every minute and reloads itself when they change. So a renewed certificate is
in use within a minute, and no container needs the Docker socket. Its log says so:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml logs nginx | grep tls.sh

### Let's Encrypt (`TLS_CERT_MODE=letsencrypt`)

For a server reachable from the internet. Before the first deploy, the domain's DNS must
point at the server and port 80 must be open to the internet; Let's Encrypt checks both.
Choosing this mode accepts the Let's Encrypt Subscriber Agreement. If the domain has CAA
records, they must list `letsencrypt.org`.

Nothing is installed on the host. The `certbot` container keeps its certificates in
`/etc/letsencrypt` on the host and answers the challenge through `/var/www/certbot`,
which nginx serves on port 80 (the paths the certbot docs use). It runs only in this mode:
it is in the compose profile `letsencrypt`, which `deploy.sh` turns on, so commands that
name it need `--profile letsencrypt`.

1. On the first deploy nginx finds no certificate and serves port 80 only.
2. `certbot` waits until nginx serves the challenge directory, then asks for the
   certificate. If that fails (usually DNS or port 80), it logs why and tries again an
   hour later, so it never runs into Let's Encrypt's limit on failed attempts.
3. Within a minute nginx sees the certificate, enables HTTPS and reloads.
4. `certbot` then runs `certbot renew` every 12 hours; it renews 30 days before expiry.

To follow it, or to check renewal:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile letsencrypt logs -f certbot
    docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile letsencrypt exec certbot certbot renew --dry-run

Let's Encrypt no longer emails before a certificate expires, and a renewal that keeps
failing shows only in that log. So check now and then, for example with the uptime
monitor (Monitoring, above) if it can alert on certificate expiry, or by hand: the log
should show no `Renewal failed`, and the expiry date should be more than 30 days away
(certbot renews at 30):

    echo | openssl s_client -connect <SITE_DOMAIN>:443 -servername <SITE_DOMAIN> 2>/dev/null \
        | openssl x509 -noout -enddate

### Own certificate (`TLS_CERT_MODE=own`)

For a server reachable only inside a network or VPN, where Let's Encrypt cannot reach
port 80, with a certificate from the organization's IT. Put the full chain (certificate
and intermediates) and the key in one directory on the host, and set `TLS_CERT_DIR`,
`TLS_CERT_FILE` and `TLS_KEY_FILE`. The directory is mounted whole and read-only, so
symlinks inside it work. nginx does not start if a file is missing, and its log says so.
To replace the certificate, replace the files; nginx reloads within a minute. Renewing
it is the owner's job; this mode runs no `certbot` container.

### A certbot installed on the host

A server whose certificate was issued by certbot installed on the host, in
`/etc/letsencrypt`, and renewed through `/var/www/certbot` (which nginx serves on port 80),
runs in own mode with those files: `TLS_CERT_DIR=/etc/letsencrypt`,
`TLS_CERT_FILE=live/<SITE_DOMAIN>/fullchain.pem` and
`TLS_KEY_FILE=live/<SITE_DOMAIN>/privkey.pem`. nginx reloads itself after each renewal, so
no deploy hook is needed; remove an old one from `/etc/letsencrypt/renewal-hooks/deploy/`. To check that renewal works (`--dry-run` touches nothing):

    sudo certbot renew --dry-run
    systemctl list-timers certbot.timer

### Moving a host certbot to the container

The container uses the same host paths as the host's certbot, so the existing certificate,
account and renewal settings carry over and nothing is issued again:

1. Check that no renewal is due in the next hour (`sudo certbot certificates`), then stop
   the host's certbot from renewing, and remove it (the Ubuntu package):

       sudo systemctl disable --now certbot.timer
       sudo apt remove certbot

2. In `.env`, set `TLS_CERT_MODE=letsencrypt` and `LETSENCRYPT_EMAIL=<maintainer
   email>`, and delete `TLS_CERT_DIR`, `TLS_CERT_FILE` and `TLS_KEY_FILE`.
3. `./infra/deploy.sh`. It sees the mode and starts the `certbot` container too. The
   certificate exists, so nginx serves HTTPS at once.
4. Check: the `certbot` log ends with a `certbot renew` that found nothing due, and

       docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile letsencrypt exec certbot certbot renew --dry-run

   passes. To go back, reverse steps 2 and 1, deploy, and remove the container that
   `deploy.sh` no longer manages:

       docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile letsencrypt rm -sf certbot

## Outside LLM providers

`LLM_PROVIDERS` in the server's `.env` names the outside providers users may choose, e.g.
`LLM_PROVIDERS=openrouter,groq`; empty or missing allows none, and no post leaves the
server. To change it, edit the line and deploy: the API and both workers read it, and all
three must agree. The API does not start on an unknown name. No key goes in `.env`: each
user saves their own in Settings › LLM account.

The API and the workers call `https://openrouter.ai` and `https://api.groq.com`. Check Groq from the
server before allowing it (any HTTP status means that the host is reachable):

    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T worker-light \
        uv run --no-sync python -c "import http.client; c = http.client.HTTPSConnection('api.groq.com', timeout=10); c.request('GET', '/'); print(c.getresponse().status)"

All runs on one key share its per-minute limit through Redis, under a hash of the key
(`llm-limit:*`). These entries expire by themselves.

`LLM_PARALLEL_REQUESTS` in `.env`, 8 by default, is how many requests one run may have at an
outside provider at the same time. A run on a free plan sends one at a time whatever it says.
Lower it if a provider often refuses requests of paid accounts. The workers read it, so a
change needs a deploy.

## Outbound access

Jobs on the server reach Ollama's model registry (local model downloads), Hugging Face
(topic model weights) and the outside LLM providers that `LLM_PROVIDERS` allows, through each
user's own key. A network can block them, so the check below shows which hosts a worker container can reach.
Emotion model weights are downloaded by the emotions feature's setup job, from `worker-heavy` (Emotion models, above).

| Host | Used for |
| --- | --- |
| `registry.ollama.ai` | Ollama model manifests |
| `*.r2.cloudflarestorage.com` | Ollama model files (redirect from the registry) |
| `huggingface.co` | Hugging Face model config |
| `us.aws.cdn.hf.co` | Hugging Face weights (redirect from `huggingface.co`) |
| `openrouter.ai` | OpenRouter model list and chat |
| `api.groq.com` | Groq model list and chat (its own check is in Outside LLM providers, above) |

If something is blocked, these are the hosts to give whoever runs the network. The two
storage hosts are where the files were served from when the list was written; the CDN host
names can change.

To run the check, run this from the repository root. Without `OPENROUTER_API_KEY` in
`.env` the chat step is skipped; the output never prints the key. `worker-light` loads
`.env` itself, so a key added there reaches the worker only after it is recreated: the
next `up -d`, or

    docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d worker-light

    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T worker-light python - <<'EOF'
    import json, os, time, urllib.error, urllib.parse, urllib.request

    KEY = os.environ.get("OPENROUTER_API_KEY", "")
    print("proxy env:", sorted(k for k in os.environ if "proxy" in k.lower()) or "none")

    def get(url, headers=None, data=None):
        req = urllib.request.Request(url, data=data, headers=headers or {})
        start = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
                return r.status, body, r.geturl(), time.monotonic() - start
        except urllib.error.HTTPError as e:
            return e.code, e.read(), url, time.monotonic() - start
        except Exception as e:
            return f"FAILED {type(e).__name__}: {e}", b"", url, time.monotonic() - start

    def report(name, status, body, final_url, secs):
        host = urllib.parse.urlparse(final_url).hostname
        print(f"{name}: {status}, {len(body)} bytes from {host}, {secs:.1f}s")

    # Ollama registry: manifest, then the smallest file of the model
    accept = {"Accept": "application/vnd.docker.distribution.manifest.v2+json"}
    s, b, u, t = get("https://registry.ollama.ai/v2/library/llama3.1/manifests/8b", accept)
    report("ollama manifest", s, b, u, t)
    if s == 200:
        layer = min(json.loads(b)["layers"], key=lambda l: l["size"])
        report("ollama file", *get(f"https://registry.ollama.ai/v2/library/llama3.1/blobs/{layer['digest']}"))

    # Hugging Face: a small file, and a weights file that goes through the CDN
    repo = "https://huggingface.co/hf-internal-testing/tiny-random-bert/resolve/main"
    report("hf config", *get(f"{repo}/config.json"))
    report("hf weights", *get(f"{repo}/pytorch_model.bin"))

    # OpenRouter: models list, then a tiny chat completion on a free model
    s, b, u, t = get("https://openrouter.ai/api/v1/models")
    report("openrouter models", s, b, u, t)
    if not KEY:
        print("openrouter chat: skipped, OPENROUTER_API_KEY is not set")
    elif s != 200:
        print("openrouter chat: skipped, the models list failed")
    else:
        free = [m["id"] for m in json.loads(b)["data"] if m["id"].endswith(":free")][:5]
        if not free:
            print("openrouter chat: skipped, no free model listed")
        for model in free:
            body = json.dumps({"model": model, "max_tokens": 5,
                               "messages": [{"role": "user", "content": "Say OK"}]}).encode()
            s2, b2, u2, t2 = get("https://openrouter.ai/api/v1/chat/completions",
                                 {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}, body)
            report(f"openrouter chat ({model})", s2, b2, u2, t2)
            if s2 == 200:
                break
            print("   ", b2[:200].decode(errors="replace"))
    EOF

The product does not use a server-wide OpenRouter key: each user enters their own in
Settings (#240). `OPENROUTER_API_KEY` in the server's `.env` is a test key that exists only
so this check can make one chat completion, on a `:free` model; without it the chat step is
skipped. In that account's settings, keep prompt logging and training on inputs off.
