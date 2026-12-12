# Server setup

Production runs on the BGU VM (`social-analysis.cis.bgu.ac.il`) with
`docker-compose.yml` + `docker-compose.prod.yml`. nginx is the only service exposed
to the network; Postgres and the API listen on `127.0.0.1` only.

All commands below run on the server from the repository root, as the `deploy` user
(`sudo -iu deploy`, see Runner setup), which owns the checkout.

Every production `docker compose` command needs `IMAGE_TAG`, the deployed images. The
checkout is the deployed commit, so set it once per shell:

    export IMAGE_TAG=sha-$(git rev-parse HEAD)

Pass `--no-build` to every production `up`: the services keep the `build` that
development uses, so without it Compose would build an image it does not find instead of
failing.

## Deploy

Production runs the images that the `main` workflow builds on GitHub for every commit on
`main` whose checks (backend, frontend, nginx) all pass: `ghcr.io/amitdvash/social-population-analysis/api`
and `.../nginx`, tagged `sha-<commit>` and, for a merged PR, `pr-<N>`. Nothing is built on
the server. A commit whose checks failed has no images, so it cannot be deployed.

To deploy: GitHub, Actions, workflow `deploy`, Run workflow, branch `main`. The `version`
field takes `pr-<N>` (a merged PR; the workflow looks up its merge commit), a commit SHA
on `main`, or nothing for the newest commit on `main`. The run executes `main`'s
`infra/deploy.sh <sha>` on the server through the self-hosted runner, against the
server's checkout, so no VPN is needed. Only one deploy runs at a time; a second waits.

The workflow and `deploy.sh` check everything first, and if a check fails nothing on the
server changes and the run fails with one line saying why:

| Message | Meaning |
| --- | --- |
| `PR #N is not merged` | The PR is open or was closed without merging. |
| `... is not on main` | The version is not a commit on `main`. |
| `The images of the newest commit on main ... do not exist yet` | Its `main` workflow is still running (wait for it), or its checks failed (fix forward). |
| `The images of <sha> do not exist` | Its checks failed, or it was merged before images were built (before this deploy flow). |
| `... crosses a migration` | Going back to a version with a different set of migrations; see Rollback. |
| `<N> job(s) running` | A deploy restarts the workers, which would kill the running jobs. Deploy when they finish. Queued jobs are fine: they wait in Redis. |
| `POSTGRES_...` / `data/ ...` | `.env` or the owner of `data/` is wrong; see below. |

Before the job check it pulls the two images, which changes nothing that runs. Then it
checks out the commit (the checkout is always the deployed version), recreates the stack
with `docker compose ... up -d --no-build --wait`, removes the previous images, and checks
`https://social-analysis.cis.bgu.ac.il/api/health` through nginx and TLS on the server
itself (`curl --resolve` to `127.0.0.1`), since the server may not reach its own public
address. It tries 30 times, 10 seconds apart, each try up to 10 seconds: 5 to 10 minutes
in all. If none passes, the run fails. A run that takes over 30 minutes is cancelled.

**A PR that needs a new `.env` value names it in its Deploy line. Add the value to the
server's `.env` (over VPN) before running the deploy**, or the new version starts without
it.

### Rollback

Deploy an older version: the same workflow with its `pr-<N>`. The first images are those
of the merge that added this flow (issue #41), so there is nothing older to go back to.

`deploy.sh` refuses to go back across a migration: an older version cannot run on the
newer schema. Prefer fixing forward with a new PR. If going back is the only way, do it by
hand over VPN:

1. Find the newest migration of the target version:
   `git show <target sha>:backend/alembic/versions/` lists them; take the revision id.
2. With the current version still deployed, downgrade the schema (this can drop data the
   newer migrations added):

       docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api \
           uv run --no-sync alembic downgrade <revision>

3. Check out the target, so `deploy.sh` no longer sees the migration as crossed, and
   deploy it: `git checkout --detach <target sha>`, then `./infra/deploy.sh <target sha>`.

### By hand

`./infra/deploy.sh [<commit sha>]` runs the same way from the root of the server's
checkout, for example if the runner is down. It takes a SHA, not `pr-<N>`: the merge
commit is on the PR's page. Run it as `deploy`. It needs a `docker login ghcr.io` with a classic
token that has only `read:packages`, and for `git fetch` a fine-grained token with
read-only Contents on this repository; neither is stored:

    docker login ghcr.io -u <github user>          # paste the read:packages token
    export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.https://github.com/.extraheader
    read -rs TOKEN && export GIT_CONFIG_VALUE_0="AUTHORIZATION: basic $(printf 'x-access-token:%s' "$TOKEN" | base64 -w0)"
    ./infra/deploy.sh <commit sha>
    docker logout ghcr.io

### `.env` and `data/`

`docker-compose.prod.yml` sets `ENVIRONMENT=production` on the `api`, which refuses to
start with any public value from `.env.example`. The server's `.env` needs:

- `JWT_SECRET`: generate it once with `openssl rand -base64 48` and keep it out of
  git. Changing it later logs everyone out.
- `POSTGRES_PASSWORD`: not the `.env.example` value (`dev`); `deploy.sh` refuses it.
  Postgres reads this variable only when its volume is first created, so on an existing
  database change the password inside Postgres first, then put the same value in `.env`:

      docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db \
          psql -U <POSTGRES_USER> -d <POSTGRES_DB> -c "\password <POSTGRES_USER>"

  `\password` prompts for the new password, so it stays out of shell history.
- `POSTGRES_APP_USER` and `POSTGRES_APP_PASSWORD`: the role api and the workers connect
  as (below). Generate the password with `openssl rand -hex 32`.

The backend containers (`api` and the workers) run as the unprivileged user `app`
(uid and gid 1000, set in `backend/Dockerfile`), not as root, so a compromised app cannot
change the container's own files. They write only to `data/`, which is a bind mount from
the repository directory. If `data/` is ever created by root (Docker creates a missing
mount directory as root), make it theirs:

    sudo chown -R 1000:1000 data

`deploy.sh` checks the owner of `data/` and of everything inside it, and stops before
changing anything if one is wrong.

### Images, migrations and a failed start

Base images are pinned to exact versions (`backend/Dockerfile`, `frontend/Dockerfile`,
`docker-compose.yml`), so a rebuild never changes them. This also means they get no
security fixes by themselves: raise the pins from time to time and read the CI result.
Postgres stays on major 18: its data volume cannot be opened by another major version.

The `api` container runs `alembic upgrade head` before it starts uvicorn. If a
migration fails, the container exits and keeps restarting, so nginx returns 502 until
the migration is fixed; new code never runs against an old schema. Check the reason
with `docker compose logs api`.

nginx is (re)started only after the `api` healthcheck passes. A deploy that changes the
frontend removes the old nginx container first, so if the `api` never becomes healthy (a
failed migration, or one longer than about 3.5 minutes), the new nginx is never started
and the whole site is down: no 502 page, no redirect from port 80. The deploy run fails
and the uptime monitor alerts. nginx stays down even after the `api` recovers. To
recover, read the reason, merge a fix and deploy it:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml logs api

To bring the page back meanwhile, start nginx without waiting for the `api`:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --no-build --no-deps nginx

## Runner setup

Once, before the first deploy. The runner is GitHub's agent on the server: it polls
GitHub for deploy runs over outbound HTTPS, so nothing listens for inbound connections.

1. Create the user `deploy` with a uid other than 1000, and give it Docker. The backend
   containers run as uid 1000, so a container escape must not land on a user that can
   run Docker:

       sudo useradd --create-home --shell /bin/bash deploy
       id -u deploy                                  # must not be 1000
       sudo usermod -aG docker deploy

2. Give `deploy` the checkout, except `data/`, which stays uid 1000. `.env` stays mode
   600, now owned by `deploy`. Point `origin` at the HTTPS URL, which the deploy run
   authenticates to with its own token:

       cd <checkout>
       sudo find . -path ./data -prune -o -exec chown deploy:deploy {} +
       sudo -u deploy git remote set-url origin https://github.com/amitdvash/social-population-analysis.git

3. In the repository settings, Secrets and variables, Actions, Variables: set
   `DEPLOY_PATH` to the checkout's absolute path.
4. Settings, Actions, Runners, New self-hosted runner, Linux. As `deploy`
   (`sudo -iu deploy`), run the download and `./config.sh` commands it shows, in
   `~/actions-runner`, adding `--labels production`; the token it shows is valid for one
   hour. Then, as an admin (`deploy` has no sudo, and its home is not readable by others),
   install it as a service that runs as `deploy`:

       sudo bash -c 'cd /home/deploy/actions-runner && ./svc.sh install deploy && ./svc.sh start'

5. Run the deploy workflow with an empty version. It deploys the newest commit on
   `main`; the first one with images is the merge of this flow (issue #41). After it
   succeeds, remove what the old builds left: `docker image ls` shows the old locally
   built `*-api` and `*-nginx` images; remove them with `docker image rm`, then
   `docker builder prune -af`.

From then on, run the commands in this file as `deploy`.

**Risk, accepted by Amit on 12/12/2026.** Any workflow that someone with write access to
the repository dispatches or pushes, on any branch, can target this runner with
`runs-on: self-hosted`, and runs as `deploy`. Through Docker that is root on the server, and
`deploy` owns `.env`. The `main`-only check in `deploy.yml` does not prevent it: a branch can
change that file. Only the team has write access, and the same people can already push to
`main`. Only `deploy.yml` uses `self-hosted`. Limiting the runner to that one workflow
needs an organization runner group.

## Local development

`docker compose up` also runs the backend as uid 1000, and mounts `./data` and the source
read-write from your checkout. On macOS and Windows (Docker Desktop) file ownership is
mapped and nothing needs doing. On Linux, run `mkdir -p data` before the first
`docker compose up`: `data/` is gitignored, so it does not exist in a fresh clone, and
Docker would create it owned by root. With uid 1000, normally your own user, that is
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
2. Check out the new code and recreate `db`, so it gets those variables and the script.
   This restarts Postgres, so do it when no job is running: a running job fails, and the
   api reconnects on its own. `--wait` returns once Postgres accepts connections:

       git fetch origin main
       git checkout --detach origin/main
       docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --wait db

3. Run the script:

       docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db \
           sh /docker-entrypoint-initdb.d/create-app-role.sh

   It creates the role if it is missing, sets its password from `.env`, and makes it the
   owner of the database and of every table, sequence and view in `public`, including
   `alembic_version`. The password is read from the container's environment, so it stays
   out of the shell history and the process list, and the script keeps it out of the
   Postgres log if the statement fails. Running it again changes nothing, so it is also
   how to change the app's password: edit `.env`, then repeat steps 2 and 3 and deploy.
4. Deploy (see Deploy).

If the deploy runs before step 3, the role does not exist yet: the `api` restarts in a
loop, its log shows `password authentication failed for user "<POSTGRES_APP_USER>"`, and
the site returns 502. No data is touched. To recover, run step 3, then deploy again.

To check, every table should be owned by the app role:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db \
        sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'

## Frontend

`nginx` is built from `frontend/Dockerfile`: a Node build stage runs `npm ci` and
`npm run build`, and the `dist/` output is copied into the nginx image. The `main`
workflow builds it on GitHub with the API image, so a deploy ships the page too.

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
    docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --no-build <service>

Disk: free space on the server, and how much of it Docker's images, containers and
volumes take:

    df -h
    docker system df

## Monitoring

A server cannot report its own outage: if it is down, nothing on it runs to send the
alert. So an external uptime monitor checks the site from outside. Any such service works;
we use UptimeRobot. Set up two monitors, each checking hourly and alerting the team by
email:

- `https://social-analysis.cis.bgu.ac.il/api/health`: the site is down. It passes only
  when nginx and the API both answer.
- `https://social-analysis.cis.bgu.ac.il/api/health/disk`: the disk is low. It returns
  503 when the disk that holds `data/` has less than 20 GB free, room for two maximum
  uploads. Then check `df -h` and `docker system df` (above) and free space.

The disk check measures only the partition that holds `data/`. Logs, images, build cache
and the Postgres and Redis volumes live under `/var/lib/docker`, so the check covers them
only if that is the same partition. To confirm, compare the "Mounted on" column of:

    df -h /var/lib/docker data

Both are unauthenticated and never return sizes or paths; the disk check answers 503
with the error code `disk_low`.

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
        https://social-analysis.cis.bgu.ac.il/api/projects/1/datasets
    rm /tmp/big.bin

## First admin

On a fresh database, create the first admin. The command prompts for the password
without echoing it, so the password stays out of shell history:

    docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api \
        uv run --no-sync python -m src.accounts.cli create-admin \
        --email <email> --full-name "<full name>"

It fails, and changes nothing, if a user with that email already exists.

## HTTPS certificate (Let's Encrypt)

The certificate is issued and renewed by certbot installed on the host. `bgu.ac.il`
lists `letsencrypt.org` in its CAA records, so Let's Encrypt is an authorized issuer
for the university's domains.

### First issue

nginx must already serve `/.well-known/acme-challenge/` on port 80, but cannot
start with the HTTPS server block before the certificate exists. So the first issue
is done in order:

1. Check out commit `3ddec10` (from PR #42), which serves the ACME challenge on
   port 80 but has no HTTPS server block yet, and start the stack.
2. Install certbot and issue the certificate into the directory nginx serves:

       sudo apt install certbot
       sudo mkdir -p /var/www/certbot
       sudo certbot certonly --webroot -w /var/www/certbot \
           -d social-analysis.cis.bgu.ac.il --email <maintainer email> --no-eff-email

3. Install the hook that reloads nginx after every renewal:

       sudo ln -s "$PWD/infra/certbot/reload-nginx.sh" /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh

4. Deploy `main` (HTTPS server block, redirect from port 80; see Deploy). Restarting
   the old container would not do: it lacks port 443 and the new mounts.

### Renewal

The Ubuntu certbot package runs `certbot renew` twice a day from a systemd timer, and
renews certificates within 30 days of expiry. After a renewal the hook reloads nginx.
To check that renewal works:

    sudo certbot renew --dry-run
    systemctl list-timers certbot.timer

`--dry-run` does not run deploy hooks, so check the reload hook on its own:

    sudo /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh

## Outbound access

Jobs on the server reach Ollama's model registry (local model downloads), Hugging Face
(emotion and topic model weights) and, in Extension 2, OpenRouter (#69), through each
user's own key. The BGU network could block them, so the check below shows which hosts a worker container can reach.

Result on 11/12/2026, from the `worker-light` container, with no proxy: everything is
reachable over HTTPS.

| Host | Used for | Result | Time |
| --- | --- | --- | --- |
| `registry.ollama.ai` | Ollama model manifests | 200 | 1.1s |
| `*.r2.cloudflarestorage.com` | Ollama model files (redirect from the registry) | 200 | 0.6s |
| `huggingface.co` | Hugging Face model config | 200 | 0.3s |
| `us.aws.cdn.hf.co` | Hugging Face weights (redirect from `huggingface.co`) | 200 | 0.9s |
| `openrouter.ai` | OpenRouter model list and chat | 200 | 0.3s / 1.0s |

If something gets blocked later, these are the hosts to give BGU IT. The two storage
hosts are where the files were served from that day; the CDN host names can change.

To repeat the check, run this from the repository root. Without `OPENROUTER_API_KEY` in
`.env` the chat step is skipped; the output never prints the key. `worker-light` loads
`.env` itself, so a key added there reaches the worker only after it is recreated: the
next `up -d`, or

    docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --no-build worker-light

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
Settings (#69). `OPENROUTER_API_KEY` in the server's `.env` is a test key that exists only
so this check can make one chat completion; without it the chat step is skipped. The
account is a free one with no credit, so only `:free` models work. In the account
settings, prompt logging and training on inputs stay off.
