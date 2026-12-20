#!/usr/bin/env bash
# Installs the whole system on this machine, or updates an installation made by it.
# The first run asks a few questions, checks the machine and changes nothing until every
# check passes. Later runs ask nothing: they keep .env, update the code and restart.
# README.md ("Install") says what each mode needs; infra/README.md explains the settings.
#
# Written for bash 3.2 too (macOS), so no associative arrays or mapfile.
set -euo pipefail

REPO_ROOT=$(cd "$(dirname "$0")" && pwd)
LOCAL_FILES=(-f docker-compose.yml -f docker-compose.local.yml)
SERVER_FILES=(-f docker-compose.yml -f docker-compose.prod.yml)
# The ports the stack publishes on 127.0.0.1 in both modes: the API and Postgres.
API_PORT=8000
POSTGRES_PORT=5433
# What one heavy worker needs for the emotion models and DuckDB (docs/adr/emotions-module.md).
HEAVY_WORKER_GIB=6
GIB=1073741824

problems=()

say() { printf '%s\n' "$*"; }
warn() { printf 'Warning: %s\n' "$*" >&2; }
die() {
    printf '\nStopped: %s\n' "$*" >&2
    exit 1
}

# A missing prerequisite. Collected, so the owner sees everything to fix at once.
problem() { problems+=("$1"); }

stop_if_problems() {
    [ ${#problems[@]} -eq 0 ] && return 0
    printf '\nNothing was changed. Fix the following, then run ./setup.sh again:\n' >&2
    for message in "${problems[@]}"; do
        printf '\n  - %s\n' "$message" >&2
    done
    exit 1
}

# ask VAR "question" [default]: reads one line into VAR. Answers can also come from a pipe
# (CI does that), so the prompt goes to stderr and the end of input stops the script.
ask() {
    # Prefixed locals: printf -v would set a local of the same name, not the caller's.
    local _ask_reply _ask_prompt=$2
    [ $# -ge 3 ] && [ -n "$3" ] && _ask_prompt="$_ask_prompt [$3]"
    printf '%s: ' "$_ask_prompt" >&2
    IFS= read -r _ask_reply || die "no answer to \"$2\" (the input ended)"
    [ -z "$_ask_reply" ] && [ $# -ge 3 ] && _ask_reply=$3
    printf -v "$1" '%s' "$_ask_reply"
}

ask_secret() {
    local _ask_reply
    printf '%s: ' "$2" >&2
    IFS= read -rs _ask_reply || die "no answer to \"$2\" (the input ended)"
    printf '\n' >&2
    printf -v "$1" '%s' "$_ask_reply"
}

# ask_yes_no "question" y|n: succeeds on yes.
ask_yes_no() {
    local answer
    while :; do
        ask answer "$1 (y/n)" "$2"
        case "$answer" in
            y | Y | yes) return 0 ;;
            n | N | no) return 1 ;;
        esac
    done
}

as_root() {
    if [ "$(id -u)" -eq 0 ]; then "$@"; else sudo "$@"; fi
}

# The last value of NAME in .env, without quotes.
env_value() {
    sed -n "s/^$1=//p" .env | tail -n 1 | tr -d "\"'"
}

compose() {
    if [ "$mode" = local ]; then
        docker compose "${LOCAL_FILES[@]}" "$@"
    else
        docker compose "${SERVER_FILES[@]}" "$@"
    fi
}

# Runs a backend command in the api container. No input: it must never read the answers
# meant for this script.
api_command() {
    compose exec -T api uv run --no-sync python -m "$@" </dev/null
}

port_in_use() {
    (: <"/dev/tcp/127.0.0.1/$1") 2>/dev/null
}

uses_docker_desktop() {
    [ "$(docker info --format '{{.OperatingSystem}}')" = "Docker Desktop" ]
}

# --- Checks -------------------------------------------------------------------------------

check_docker() {
    local install_link=https://docs.docker.com/get-started/get-docker/
    [ "$mode" = server ] && install_link=https://docs.docker.com/engine/install/ubuntu/
    if ! command -v docker >/dev/null; then
        problem "Docker is not installed. Install it from $install_link (this script does not install it)."
        return 0
    fi
    local version
    if ! version=$(docker compose version --short 2>/dev/null); then
        problem "Docker Compose v2 (the 'docker compose' command) is missing. Install it from $install_link."
        return 0
    fi
    version=${version#v}
    if [ "${version%%.*}" -lt 2 ] 2>/dev/null; then
        problem "Docker Compose $version is too old; version 2 or later is needed ($install_link)."
    fi
    local output
    if ! output=$(docker info 2>&1 >/dev/null); then
        case "$output" in
            *"permission denied"*)
                problem "Your user cannot use Docker. Run: sudo usermod -aG docker \$USER, then log out and in again (https://docs.docker.com/engine/install/linux-postinstall/)."
                ;;
            *)
                problem "Docker is installed but not running. Start it (Docker Desktop, or: sudo systemctl start docker)."
                ;;
        esac
    fi
}

check_openssl() {
    command -v openssl >/dev/null ||
        problem "openssl is missing; it generates the passwords. On Ubuntu: sudo apt install openssl."
}

check_ubuntu_lts() {
    local id="" version=""
    if [ -r /etc/os-release ]; then
        # shellcheck source=/dev/null
        id=$(. /etc/os-release && printf '%s' "${ID:-}")
        # shellcheck source=/dev/null
        version=$(. /etc/os-release && printf '%s' "${VERSION:-}")
    fi
    case "$id $version" in
        "ubuntu "*LTS*) ;;
        *) problem "Server mode runs only on Ubuntu LTS; this is '${id:-unknown} $version'." ;;
    esac
}

check_sudo() {
    [ "$(id -u)" -eq 0 ] && return 0
    if ! command -v sudo >/dev/null; then
        problem "sudo is missing; it is needed to give data/ and models/ to the app's user."
        return 0
    fi
    say "Some steps need sudo (named when they run); it may ask for your password now."
    sudo -v || problem "sudo did not work for your user; ask the server's administrator for sudo rights."
}

# The backend runs as uid 1000 and writes to data/ and models/. Docker Desktop maps file
# ownership itself; elsewhere the directories must belong to uid 1000, which takes sudo
# unless this user is uid 1000.
needs_chown() {
    ! uses_docker_desktop && [ "$(id -u)" -ne 1000 ]
}

check_ports_free() {
    local port
    for port in "$@"; do
        port_in_use "$port" &&
            problem "Port $port is already in use on this machine; stop what uses it (on Linux, sudo ss -ltnp 'sport = :$port' shows it)."
    done
    return 0
}

is_private_address() {
    case "$1" in
        10.* | 127.* | 192.168.* | 172.1[6-9].* | 172.2[0-9].* | 172.3[01].* | 169.254.*) return 0 ;;
        100.6[4-9].* | 100.[7-9][0-9].* | 100.1[01][0-9].* | 100.12[0-7].*) return 0 ;;
        ::1 | fe80:* | fc* | fd*) return 0 ;;
    esac
    return 1
}

# Compares the domain's addresses with this machine's. Behind NAT (most clouds) the public
# address is not on any interface, so then the owner confirms instead of a false failure.
check_domain_points_here() {
    local domain=$1 resolved local_addresses address
    # getent fails when the name does not resolve; that is the empty case below.
    resolved=$( (getent ahosts "$domain" || true) | awk '{print $1}' | sort -u | xargs)
    if [ -z "$resolved" ]; then
        problem "$domain does not resolve. Create a DNS record (A, or AAAA) that points it at this server, wait until it is visible, then run ./setup.sh again."
        return 0
    fi
    local_addresses=$(hostname -I | xargs)
    for address in $resolved; do
        case " $local_addresses " in *" $address "*) return 0 ;; esac
    done
    for address in $local_addresses; do
        if ! is_private_address "$address"; then
            problem "$domain points to $resolved, but this server's addresses are $local_addresses. Point the DNS record at this server."
            return 0
        fi
    done
    say "$domain points to $resolved. This server has only private addresses ($local_addresses),"
    say "so it is probably behind NAT and this script cannot tell whether that is its public address."
    ask_yes_no "Is $resolved the public address of this server?" n ||
        problem "Point the DNS record of $domain at this server's public address."
}

# Prints a file this user may not read (a key under /etc/letsencrypt belongs to root).
read_file() {
    if [ -r "$1" ]; then cat -- "$1"; else as_root cat -- "$1"; fi
}

file_exists() {
    [ -f "$1" ] || as_root test -f "$1"
}

check_own_certificate() {
    local cert=$TLS_CERT_DIR/$TLS_CERT_FILE key=$TLS_CERT_DIR/$TLS_KEY_FILE ok=yes
    file_exists "$cert" || { problem "The certificate file $cert does not exist." && ok=no; }
    file_exists "$key" || { problem "The key file $key does not exist." && ok=no; }
    [ "$ok" = yes ] || return 0
    local cert_public_key
    cert_public_key=$(read_file "$cert" | openssl x509 -noout -pubkey 2>/dev/null || true)
    if [ -z "$cert_public_key" ] ||
        [ "$cert_public_key" != "$(read_file "$key" | openssl pkey -pubout 2>/dev/null || true)" ]; then
        problem "$key is not the key of the certificate $cert (or one of them is not a PEM file)."
        return 0
    fi
    case "$(read_file "$cert" | openssl x509 -noout -checkhost "$SITE_DOMAIN" 2>/dev/null)" in
        *"does match"*) ;;
        *) problem "The certificate $cert is not for $SITE_DOMAIN." ;;
    esac
    read_file "$cert" | openssl x509 -noout -checkend 0 >/dev/null ||
        problem "The certificate $cert has expired."
}

# --- Questions ----------------------------------------------------------------------------

ask_mode() {
    say "Modes:"
    say "  local   this computer only, at http://localhost; no domain or certificate needed"
    say "  server  a site on your domain, over HTTPS, with its certificate renewed automatically"
    while :; do
        ask mode "Mode (local or server)" local
        case "$mode" in local | server) return 0 ;; esac
    done
}

ask_local_port() {
    while :; do
        ask LOCAL_PORT "Port for the site (http://localhost:<port>)" 8080
        case "$LOCAL_PORT" in
            *[!0-9]* | "") say "A port is a number." ;;
            *) if port_in_use "$LOCAL_PORT"; then say "Port $LOCAL_PORT is in use; choose another."; else return 0; fi ;;
        esac
    done
}

ask_domain() {
    local label='[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?'
    while :; do
        ask SITE_DOMAIN "The site's domain, without https:// (e.g. analysis.example.org)"
        [[ "$SITE_DOMAIN" =~ ^$label(\.$label)+$ ]] && return 0
        say "That is not a domain name."
    done
}

ask_certificate() {
    say "HTTPS certificate:"
    say "  letsencrypt  free, issued and renewed automatically; the server must be reachable"
    say "               from the internet on port 80"
    say "  own          your own certificate files, e.g. from your IT, for a server reachable"
    say "               only inside a network or VPN; renewing them is up to you"
    while :; do
        ask TLS_CERT_MODE "Certificate (letsencrypt or own)" letsencrypt
        case "$TLS_CERT_MODE" in letsencrypt | own) break ;; esac
    done
    if [ "$TLS_CERT_MODE" = letsencrypt ]; then
        while :; do
            ask LETSENCRYPT_EMAIL "Contact email for the Let's Encrypt account"
            [[ "$LETSENCRYPT_EMAIL" =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$ ]] && break
            say "That is not an email address."
        done
        say "Let's Encrypt issues certificates under its Subscriber Agreement:"
        say "https://letsencrypt.org/repository/"
        ask_yes_no "Do you accept it?" n ||
            die "Let's Encrypt needs the agreement; run ./setup.sh again and choose 'own' to use your own certificate."
        return 0
    fi
    while :; do
        ask TLS_CERT_DIR "Directory that holds the certificate files (absolute path)"
        case "$TLS_CERT_DIR" in /*) break ;; esac
        say "Give an absolute path, starting with /."
    done
    TLS_CERT_DIR=${TLS_CERT_DIR%/}
    ask TLS_CERT_FILE "Certificate file with its full chain, inside that directory" fullchain.pem
    ask TLS_KEY_FILE "Private key file, inside that directory" privkey.pem
}

# Starting values from the cores and memory Docker can use (on Docker Desktop that is its
# VM, not the whole computer). Our server, 8 cores and 15 GiB, gets 8, 1, 6g and 6.
ask_worker_sizes() {
    local cores memory_bytes memory_gib by_memory by_cores
    read -r cores memory_bytes <<<"$(docker info --format '{{.NCPU}} {{.MemTotal}}')"
    memory_gib=$((memory_bytes / GIB))
    # Light jobs mostly wait for the LLM, so one per core.
    LIGHT_WORKERS=$((cores > 2 ? cores : 2))
    # Each heavy worker gets its memory limit; about 4 GiB stay for the rest.
    if [ "$memory_gib" -ge $((HEAVY_WORKER_GIB + 4)) ]; then
        HEAVY_WORKER_MEM_LIMIT=${HEAVY_WORKER_GIB}g
    else
        HEAVY_WORKER_MEM_LIMIT=$((memory_gib > 6 ? memory_gib - 4 : 2))g
        warn "Docker has ${memory_gib} GiB of memory. The emotions feature needs about ${HEAVY_WORKER_GIB} GiB, so on large datasets its jobs may be stopped for lack of memory."
    fi
    by_memory=$(((memory_gib - 4) / HEAVY_WORKER_GIB))
    by_cores=$((cores / 8))
    HEAVY_WORKERS=$((by_memory < by_cores ? by_memory : by_cores))
    [ "$HEAVY_WORKERS" -ge 1 ] || HEAVY_WORKERS=1
    # The heavy workers share the cores, leaving two for the API and the database.
    OMP_NUM_THREADS=$(((cores - 2) / HEAVY_WORKERS))
    [ "$OMP_NUM_THREADS" -ge 1 ] || OMP_NUM_THREADS=1

    say "Docker can use $cores cores and $memory_gib GiB of memory. Suggested workers:"
    say "  light-queue workers (questionnaires):        $LIGHT_WORKERS"
    say "  heavy-queue workers (emotions, topics):      $HEAVY_WORKERS"
    say "  memory limit of each heavy worker:           $HEAVY_WORKER_MEM_LIMIT"
    say "  inference threads of each heavy worker:      $OMP_NUM_THREADS"
    ask_yes_no "Use these values?" y && return 0
    ask_number LIGHT_WORKERS "Light-queue workers" "$LIGHT_WORKERS"
    ask_number HEAVY_WORKERS "Heavy-queue workers" "$HEAVY_WORKERS"
    while :; do
        ask HEAVY_WORKER_MEM_LIMIT "Memory limit of each heavy worker (e.g. 6g)" "$HEAVY_WORKER_MEM_LIMIT"
        [[ "$HEAVY_WORKER_MEM_LIMIT" =~ ^[1-9][0-9]*[mg]$ ]] && break
        say "Write a number followed by g or m, e.g. 6g."
    done
    ask_number OMP_NUM_THREADS "Inference threads of each heavy worker" "$OMP_NUM_THREADS"
}

ask_number() {
    while :; do
        ask "$1" "$2" "$3"
        [[ "${!1}" =~ ^[1-9][0-9]*$ ]] && return 0
        say "Write a whole number of 1 or more."
    done
}

ask_smtp() {
    SMTP_HOST="" SMTP_PORT=587 SMTP_USER="" SMTP_PASSWORD=""
    say "Email lets users who forgot their password get a reset link. Without it, an admin"
    say "resets passwords on the Admin page. You can add it later in .env (infra/README.md)."
    ask_yes_no "Set up email now?" n || return 0
    ask SMTP_HOST "SMTP server (e.g. smtp.gmail.com)"
    ask_number SMTP_PORT "SMTP port (587 for STARTTLS, 465 for TLS)" 587
    ask SMTP_USER "SMTP user name (usually the email address)"
    ask_secret SMTP_PASSWORD "SMTP password (not shown; for Gmail an app password)"
    case "$SMTP_USER$SMTP_PASSWORD" in
        *"'"*) die "the SMTP user name and password cannot contain a ' character" ;;
    esac
}

# --- Changes ------------------------------------------------------------------------------

random_secret() {
    openssl rand -hex "$1"
}

# Secrets are generated, never asked: nobody needs to type or remember them.
write_env() {
    local tmp=.env.setup-tmp
    (
        umask 077
        {
            say "# Written by ./setup.sh on $(date +%Y-%m-%d). Running it again keeps this file."
            say "# .env.example and infra/README.md describe each setting."
            say "SETUP_MODE=$mode"
            say "POSTGRES_PORT=$POSTGRES_PORT"
            say "POSTGRES_USER=postgres"
            say "POSTGRES_PASSWORD=$(random_secret 32)"
            say "POSTGRES_DB=social_analysis"
            say "POSTGRES_APP_USER=app"
            say "POSTGRES_APP_PASSWORD=$(random_secret 32)"
            say "JWT_SECRET=$(random_secret 48)"
            say "LIGHT_WORKERS=$LIGHT_WORKERS"
            say "HEAVY_WORKERS=$HEAVY_WORKERS"
            say "HEAVY_WORKER_MEM_LIMIT=$HEAVY_WORKER_MEM_LIMIT"
            say "OMP_NUM_THREADS=$OMP_NUM_THREADS"
            say "SMTP_HOST=$SMTP_HOST"
            say "SMTP_PORT=$SMTP_PORT"
            say "SMTP_USER='$SMTP_USER'"
            say "SMTP_PASSWORD='$SMTP_PASSWORD'"
            if [ "$mode" = local ]; then
                say "LOCAL_PORT=$LOCAL_PORT"
                # Plain HTTP on 127.0.0.1 only, so the production checks (HTTPS, Secure
                # cookie) do not apply, and a Secure cookie would protect nothing here.
                say "ENVIRONMENT=development"
                say "SESSION_COOKIE_SECURE=false"
                say "PUBLIC_BASE_URL=http://localhost:$LOCAL_PORT"
            else
                say "SITE_DOMAIN=$SITE_DOMAIN"
                say "TLS_CERT_MODE=$TLS_CERT_MODE"
                if [ "$TLS_CERT_MODE" = letsencrypt ]; then
                    say "LETSENCRYPT_EMAIL=$LETSENCRYPT_EMAIL"
                else
                    say "TLS_CERT_DIR=$TLS_CERT_DIR"
                    say "TLS_CERT_FILE=$TLS_CERT_FILE"
                    say "TLS_KEY_FILE=$TLS_KEY_FILE"
                fi
            fi
        } >"$tmp"
    )
    mv "$tmp" .env
    say "Wrote .env, with generated passwords and secrets."
}

# Docker would create a missing bind-mount directory owned by root.
prepare_data_dirs() {
    mkdir -p data models
    needs_chown || return 0
    [ -z "$(find data models ! -uid 1000 -print -quit)" ] && return 0
    say "The app runs as uid 1000 and writes to data/ and models/, so they must belong to it:"
    say "    sudo chown -R 1000:1000 data models"
    as_root chown -R 1000:1000 data models
}

start_stack() {
    say "Building and starting the services. The first time this takes several minutes."
    if [ "$mode" = server ]; then
        # The same deploy as our own server, with its checks of .env.
        "$REPO_ROOT/infra/deploy.sh" </dev/null
        return 0
    fi
    if ! compose up -d --build --wait </dev/null; then
        die "the services did not start (error above). Each service's log says why: docker compose ${LOCAL_FILES[*]} logs --tail=50"
    fi
    # Every build leaves the previous images untagged.
    docker image prune -f >/dev/null
}

# Runs `git pull` when this checkout tracks a branch, and restarts with the new setup.sh if
# that changed anything, so an update always runs the updated script.
pull_latest() {
    if ! git rev-parse --abbrev-ref --symbolic-full-name '@{u}' >/dev/null 2>&1; then
        say "This checkout does not track a remote branch, so the code stays as it is."
        return 0
    fi
    local before
    before=$(git rev-parse HEAD)
    git pull --ff-only || die "git pull failed (reason above). Local changes to the code block updates; undo them, or commit them on another branch."
    if [ "$(git rev-parse HEAD)" != "$before" ]; then
        say "Updated the code; running the new setup.sh."
        exec bash "$REPO_ROOT/setup.sh"
    fi
}

choose_features() {
    local catalog key name description missing chosen offered=() valid
    catalog=$(api_command src.features.cli describe)
    say ""
    say "Optional features. Each can be turned on or off later in Admin > Features."
    while IFS=$'\t' read -r key name description missing; do
        if [ -n "$missing" ]; then
            say "  $key: $name. Not offered: it needs $missing in .env."
            continue
        fi
        say "  $key: $name. $description"
        offered+=("$key")
    done <<<"$catalog"
    [ ${#offered[@]} -gt 0 ] || return 0
    while :; do
        ask chosen "Features to turn on, separated by spaces (Enter for none)" ""
        valid=yes
        for key in $chosen; do
            case " ${offered[*]} " in *" $key "*) ;; *) say "No feature '$key' is offered." && valid=no ;; esac
        done
        [ "$valid" = yes ] && break
    done
    [ -n "$chosen" ] || return 0
    local result
    # shellcheck disable=SC2086 # one argument per chosen key
    result=$(api_command src.features.cli enable $chosen) ||
        warn "Some features could not be turned on (reason above); turn them on in Admin > Features."
    say "$result"
    case "$result" in
        *setting_up*) say "Their setup runs in the background; Admin > Features shows its progress." ;;
    esac
}

create_first_admin() {
    local email full_name tty=()
    # Without a terminal (answers piped in) the password lines come from the same input.
    [ -t 0 ] || tty=(-T)
    say ""
    say "The first admin account. Admins manage users and features on the site."
    while :; do
        ask email "Admin email"
        ask full_name "Admin full name"
        say "Choose the admin's password; it is typed twice and not shown."
        # The ${tty[@]+...} form, because bash before 4.4 calls an empty array unbound.
        if compose exec ${tty[@]+"${tty[@]}"} api uv run --no-sync python -m src.accounts.cli create-admin \
            --email "$email" --full-name "$full_name"; then
            admin_email=$email
            return 0
        fi
        [ -t 0 ] || die "the admin was not created (reason above)."
        say "Try again."
    done
}

# After an update a feature that is on may need its setup again (e.g. new model
# revisions); turning it on again starts the setup, and does nothing for one that is ready.
rerun_feature_setups() {
    local states key status rest
    states=$(api_command src.features.cli list)
    while read -r key status rest; do
        [ "$status" = needs_setup ] || continue
        say "Feature $key is on but needs setup, so it starts again: ${rest:-}"
        api_command src.features.cli enable "$key" ||
            warn "the setup of $key did not start (reason above); try Run setup in Admin > Features."
    done <<<"$states"
}

# nginx turns on HTTPS within a minute of the certificate appearing (infra/nginx/tls.sh).
wait_for_https() {
    local attempt
    say "Waiting for HTTPS (up to 3 minutes)..."
    for attempt in $(seq 18); do
        if compose exec -T nginx test -e /etc/nginx/https-enabled/site.conf </dev/null 2>/dev/null; then
            say "HTTPS is on."
            return 0
        fi
        [ "$attempt" -lt 18 ] && sleep 10
    done
    say ""
    say "Everything else is installed and running, but Let's Encrypt has not issued the"
    say "certificate yet, so the site answers only on port 80. Usual causes:"
    say "  - The DNS record of $SITE_DOMAIN does not point at this server's public address yet."
    say "  - Port 80 is closed to the internet (a firewall, or the cloud's security group)."
    say "  - The domain has CAA records that do not list letsencrypt.org."
    say "The reason is in the certbot log:"
    say "    docker compose ${SERVER_FILES[*]} --profile letsencrypt logs -f certbot"
    say "certbot tries again every hour, and HTTPS turns on within a minute of success."
    say "After fixing the cause, retry at once with:"
    say "    docker compose ${SERVER_FILES[*]} --profile letsencrypt restart certbot"
    exit 1
}

finish() {
    local address
    if [ "$mode" = local ]; then
        address=http://localhost:$(env_value LOCAL_PORT)
    else
        address=https://$(env_value SITE_DOMAIN)
    fi
    say ""
    say "Done. The site is at $address"
    [ -n "${admin_email:-}" ] && say "Log in as $admin_email."
    say "Features: Admin > Features. To update later: ./setup.sh (it asks nothing again)."
    if [ "$mode" = local ]; then
        say "To stop it: docker compose ${LOCAL_FILES[*]} stop; to start it again: ./setup.sh"
    fi
}

# --- Flows --------------------------------------------------------------------------------

install() {
    say "This installs the population analysis platform. It asks a few questions, checks"
    say "this machine, and changes nothing until every check passes."
    say ""
    ask_mode
    check_docker
    check_openssl
    if [ "$mode" = server ]; then
        check_ubuntu_lts
        check_sudo
        check_ports_free 80 443
    fi
    check_ports_free "$API_PORT" "$POSTGRES_PORT"
    stop_if_problems
    if [ "$mode" = local ] && needs_chown; then
        check_sudo
        stop_if_problems
    fi

    say ""
    if [ "$mode" = local ]; then
        ask_local_port
    else
        ask_domain
        check_domain_points_here "$SITE_DOMAIN"
        stop_if_problems
        ask_certificate
        [ "$TLS_CERT_MODE" = own ] && check_own_certificate
        stop_if_problems
    fi
    say ""
    ask_worker_sizes
    say ""
    ask_smtp

    say ""
    write_env
    prepare_data_dirs
    start_stack
    choose_features
    create_first_admin
    [ "$mode" = server ] && wait_for_https
    finish
}

update() {
    say "Updating the existing installation ($mode mode). .env and its secrets stay as they are;"
    say "to change a setting, edit .env and run ./setup.sh again."
    pull_latest
    check_docker
    if [ "$mode" = server ]; then
        check_ubuntu_lts
        check_sudo
    elif needs_chown; then
        check_sudo
    fi
    stop_if_problems
    prepare_data_dirs
    start_stack
    # A first run that stopped before its end has no admin yet.
    if [ "$(api_command src.accounts.cli count-admins)" = 0 ]; then
        choose_features
        create_first_admin
    else
        rerun_feature_setups
    fi
    [ "$mode" = server ] && wait_for_https
    finish
}

main() {
    cd "$REPO_ROOT"
    if [ ! -f .env ]; then
        install
        return 0
    fi
    mode=$(env_value SETUP_MODE)
    case "$mode" in
        local | server) update ;;
        *) die ".env exists but was not written by ./setup.sh (it has no SETUP_MODE). To install from scratch, move it away. To keep it, check it has every setting in .env.example and infra/README.md, add SETUP_MODE=local or SETUP_MODE=server, and run ./setup.sh again." ;;
    esac
}

# In a function, so bash has read the whole file before `git pull` can replace it.
main "$@"
