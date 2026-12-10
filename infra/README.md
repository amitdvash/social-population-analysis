# Server setup

Production runs on the BGU VM (`social-analysis.cis.bgu.ac.il`) with
`docker-compose.yml` + `docker-compose.prod.yml`. nginx is the only service exposed
to the network; Postgres and the API listen on `127.0.0.1` only.

All commands below run on the server from the repository root.

## Start or update the stack

`docker-compose.prod.yml` sets `ENVIRONMENT=production` on the `api`, which refuses to
start with any public value from `.env.example`. Before running `up -d --build`, the
server's `.env` needs:

- `JWT_SECRET`: generate it once with `openssl rand -base64 48` and keep it out of
  git. Changing it later logs everyone out.
- `POSTGRES_PASSWORD`: not the `.env.example` value (`dev`). Postgres reads this
  variable only when its volume is first created, so on an existing database change
  the password inside Postgres first, then put the same value in `.env`:

      docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db \
          psql -U <POSTGRES_USER> -d <POSTGRES_DB> -c "\password <POSTGRES_USER>"

  `\password` prompts for the new password, so it stays out of shell history.

    git pull
    docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

The `api` container runs `alembic upgrade head` before it starts uvicorn. If a
migration fails, the container exits and keeps restarting, so nginx returns 502 until
the migration is fixed; new code never runs against an old schema. Check the reason
with `docker compose logs api`.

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

The four security headers are in `infra/nginx/security-headers.conf`, mounted into the
container and included in every place that sets its own `add_header`. Add a new header
there, not in a location.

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

4. Check out `main` again (HTTPS server block, redirect from port 80) and run the
   usual `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`.
   Restarting the old container would not do: it lacks port 443 and the new mounts.

### Renewal

The Ubuntu certbot package runs `certbot renew` twice a day from a systemd timer, and
renews certificates within 30 days of expiry. After a renewal the hook reloads nginx.
To check that renewal works:

    sudo certbot renew --dry-run
    systemctl list-timers certbot.timer

`--dry-run` does not run deploy hooks, so check the reload hook on its own:

    sudo /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
