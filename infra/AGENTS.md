# Infra rules

nginx (`infra/nginx/`) and Docker Compose. Production deploy steps are in
`infra/README.md`.

## nginx
- A location goes in `infra/nginx/site.conf`, which both the HTTPS server and local mode
  (`local.conf`) include. Why: one copy of the site for both.
- Every `proxy_pass` to the API is `set $api_upstream http://api:8000;` followed by
  `proxy_pass $api_upstream;`. Never `proxy_pass http://api:8000;`. Why: a plain hostname
  is resolved once at startup, so after a deploy recreates `api` nginx returns 502 until
  it is restarted. A variable makes nginx use the `resolver`.
- A new proxying location copies the four `proxy_set_header` lines of `location /api/`
  (`Host`, `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto`). `X-Forwarded-For` is set
  to `$remote_addr`, never appended with `$proxy_add_x_forwarded_for`. Why: uvicorn trusts
  it, and an appended value keeps whatever the client sent.
- A location with its own `add_header` ends with
  `include /etc/nginx/security-headers.conf;`. Why: an `add_header` in a location drops
  the headers inherited from the server.
- A new security header goes in `infra/nginx/security-headers.conf`, not in a location.

## Compose
- A production-only change goes in `docker-compose.prod.yml`, a development-only change
  in `docker-compose.override.yml`. `docker-compose.yml` holds only what both share.

## Checks
- Nothing here can be run without a Docker daemon. The `nginx` CI workflow builds the
  image and runs `nginx -t` on every change under `infra/nginx/`; read its result in the
  PR.
- The server steps a change needs (new env var, nginx restart, volume change) go in the
  PR's "Deploy" line and, when any installation needs them, in `infra/README.md`. For a
  step that only one server needs, the "Deploy" line says that there is one, without its
  details, and whoever deploys gets them privately.
- A change to what an installation depends on (a `.env` variable, a service, volume or
  port, a host requirement, a one-time server step beyond the automatic migrations, a new
  feature or a feature's setup step, or anything else the deployment guide describes)
  checks each of `setup.sh`, `.env.example`, `docs/deployment.md` and the `install`
  workflow, updates the ones it affects, and names them in the PR's "Setup impact" line
  (`AGENTS.md`). A new variable that an installation does not need goes in the allowlist
  of `infra/check-setup-variables.py`, with the reason.
