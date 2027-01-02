#!/usr/bin/env bash
# Installs the whole system on this machine, or updates an installation made by it.
# The first run asks a few questions, checks the machine and changes nothing until every
# check passes. Later runs ask nothing: they keep .env (adding only a secret that a new
# version needs), update the code and restart. `./setup.sh resize` changes how much of the
# machine the system may use.
# docs/deployment.md says what each mode needs; infra/README.md explains the settings.
#
# Written for bash 3.2 too (macOS), so no associative arrays or mapfile.
set -euo pipefail

REPO_ROOT=$(cd "$(dirname "$0")" && pwd)
LOCAL_FILES=(-f docker-compose.yml -f docker-compose.local.yml)
SERVER_FILES=(-f docker-compose.yml -f docker-compose.prod.yml)
GPU_FILES=(-f docker-compose.gpu.yml)
# The ports a server publishes on 127.0.0.1 for the API and Postgres; local mode publishes
# neither (docker-compose.local.yml).
API_PORT=8000
POSTGRES_PORT=5433
# docker-compose.local.yml uses !reset, which needs Compose 2.24.
MIN_COMPOSE_MINOR=24
# The ollama service's limit for the local model below (infra/README.md).
OLLAMA_GIB=7
# The default of LLM_MODELS in backend/src/config.py: the model the ollama service downloads.
LOCAL_MODELS='[{"provider":"ollama","model":"llama3.1:8b","label":"Llama 3.1 8B (local)"}]'
# The outside providers in PROVIDERS (backend/src/clients/llm/registry.py).
OUTSIDE_LLM_PROVIDERS='openrouter groq'
GIB=1073741824
# How many people's analyses may run at the same moment. Assumed and not asked, because most
# owners could only guess (docs/adr/resource-sizing.md).
DEFAULT_PEOPLE=5
PEOPLE_CHOICES='5 20 50'
# What an update installs: the newest version (releases), or everything on the branch (main).
UPDATE_CHANNELS='releases main'
# The settings of .env that infra/sizing.sh decides.
SIZE_SETTINGS='LIGHT_WORKERS HEAVY_WORKERS HEAVY_WORKER_MEM_LIMIT OMP_NUM_THREADS OLLAMA_NUM_THREADS OLLAMA_GPU OLLAMA_NUM_PARALLEL CPU_SET POSTGRES_MAX_CONNECTIONS'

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

# The compose files of the mode, and the profiles .env turns on: the ollama service when
# LLM_MODELS names a local model (the test infra/deploy.sh makes too), certbot for
# Let's Encrypt.
compose_args() {
    if [ "$mode" = local ]; then
        printf '%s\n' "${LOCAL_FILES[@]}"
    else
        printf '%s\n' "${SERVER_FILES[@]}"
    fi
    if uses_local_llm; then
        [ "$(env_value OLLAMA_GPU)" = yes ] && printf '%s\n' "${GPU_FILES[@]}"
        printf '%s\n' --profile ollama
    fi
    [ "$(env_value TLS_CERT_MODE)" = letsencrypt ] && printf '%s\n' --profile letsencrypt
    return 0
}

uses_local_llm() {
    grep -E '^LLM_MODELS=' .env | tail -n 1 | grep -Eq '"provider" *: *"ollama"'
}

compose() {
    local args=() line
    while IFS= read -r line; do args+=("$line"); done < <(compose_args)
    docker compose "${args[@]}" "$@"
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
    local major=${version%%.*} minor
    minor=${version#*.}
    minor=${minor%%.*}
    if ! [ "$major" -gt 2 ] 2>/dev/null && ! { [ "$major" -eq 2 ] && [ "$minor" -ge $MIN_COMPOSE_MINOR ]; } 2>/dev/null; then
        problem "Docker Compose $version is too old; version 2.$MIN_COMPOSE_MINOR or later is needed ($install_link)."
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

# Compose names the volumes after this folder (the project name), so a new .env here meets
# the database of an earlier installation, which keeps the passwords it was created with.
compose_project_name() {
    basename "$REPO_ROOT" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-' | sed 's/^[_-]*//'
}

previous_database_volume() {
    docker volume ls -q --filter "label=com.docker.compose.project=$(compose_project_name)" \
        --filter label=com.docker.compose.volume=postgres_data
}

KEEP_ENV_ADVICE="A new .env would get new generated passwords, which the existing database refuses, so the site would not start. Put back the .env of that installation and run ./setup.sh again: that updates it and keeps its data. Never run 'docker compose down -v' or delete data/ unless you mean to delete the lab's data for good."

check_no_previous_installation() {
    local volume
    volume=$(previous_database_volume)
    if [ -n "$volume" ] || [ -n "$(ls -A data 2>/dev/null)" ]; then
        local found=data/
        [ -n "$volume" ] && found="the database volume $volume"
        problem "This folder already holds an earlier installation ($found), but no .env. $KEEP_ENV_ADVICE"
    fi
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

# The domain's addresses of one family (A or AAAA), one per line. From DNS when dig is
# installed. Otherwise from getent, which reads /etc/hosts first: a server named after the
# domain answers itself with 127.0.1.1 there, so loopback answers are dropped, and so are
# the IPv4-mapped addresses getent gives for AAAA when there is none.
domain_addresses() {
    local answers
    if command -v dig >/dev/null; then
        answers=$(dig +short "$1" "$2" || true)
    elif [ "$2" = A ]; then
        answers=$( (getent ahostsv4 "$1" || true) | awk '{print $1}')
    else
        answers=$( (getent ahostsv6 "$1" || true) | awk '{print $1}')
    fi
    if [ "$2" = A ]; then
        printf '%s\n' "$answers" | grep -E '^[0-9]+(\.[0-9]+){3}$' | grep -v '^127\.' | sort -u
    else
        printf '%s\n' "$answers" | grep -E '^[0-9a-fA-F:]+$' | grep ':' | grep -viE '^::1$' | sort -u
    fi || true
}

# match, mismatch, unsure or none, for one family. $1: the domain's addresses, $2: this
# machine's addresses of that family. Without a public address on an interface (NAT, the
# usual cloud setup for IPv4) the public one cannot be seen here, so that is unsure.
family_status() {
    local address has_public=no
    [ -n "$1" ] || { echo none && return 0; }
    for address in $1; do
        case " $2 " in *" $address "*) echo match && return 0 ;; esac
    done
    for address in $2; do
        is_private_address "$address" || has_public=yes
    done
    if [ "$has_public" = yes ]; then echo mismatch; else echo unsure; fi
}

# Compares the domain's A records with this machine's IPv4 addresses and its AAAA records
# with its IPv6 ones. Fails only when sure; when it cannot tell, the owner confirms.
check_domain_points_here() {
    local domain=$1 v4 v6 local_v4 local_v6 resolved status4 status6
    v4=$(domain_addresses "$domain" A | xargs)
    v6=$(domain_addresses "$domain" AAAA | xargs)
    resolved=$(echo "$v4 $v6" | xargs)
    local_v4=$(hostname -I | tr ' ' '\n' | grep -v ':' | xargs || true)
    local_v6=$(hostname -I | tr ' ' '\n' | grep ':' | xargs || true)
    if [ -z "$v4$v6" ]; then
        if [ -n "$(getent hosts "$domain" || true)" ]; then
            say "$domain resolves here only to a loopback address (in /etc/hosts, as the name of"
            say "this server), so this script cannot see its DNS record."
            ask_yes_no "Does the DNS record of $domain point at this server's public address?" n ||
                problem "Create a DNS record (A, or AAAA) that points $domain at this server."
            return 0
        fi
        problem "$domain does not resolve. Create a DNS record (A, or AAAA) that points it at this server, wait until it is visible, then run ./setup.sh again."
        return 0
    fi
    status4=$(family_status "$v4" "$local_v4")
    status6=$(family_status "$v6" "$local_v6")
    [ "$status4" = mismatch ] &&
        problem "The A record of $domain points to $v4, but this server's IPv4 addresses are ${local_v4:-none}. Point it at this server (visitors and Let's Encrypt use every record)."
    [ "$status6" = mismatch ] &&
        problem "The AAAA record of $domain points to $v6, but this server's IPv6 addresses are ${local_v6:-none}. Point it at this server, or delete it (visitors and Let's Encrypt use every record)."
    case "$status4 $status6" in
        *mismatch*) return 0 ;;
        *unsure*) ;;
        *) return 0 ;;
    esac
    say "$domain points to $resolved, which is not an address on this server's network"
    say "interfaces ($(echo "${local_v4:-no IPv4} $local_v6" | xargs)). Behind NAT, as on most clouds, the public"
    say "address is not on an interface, so this script cannot tell whether it reaches this server."
    ask_yes_no "Does $resolved reach this server?" n ||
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
        if ! [[ "$LOCAL_PORT" =~ ^[0-9]+$ ]] || [ "$LOCAL_PORT" -lt 1024 ] || [ "$LOCAL_PORT" -gt 65535 ]; then
            say "Choose a port from 1024 to 65535 (lower ones need root)."
        elif port_in_use "$LOCAL_PORT"; then
            say "Port $LOCAL_PORT is in use; choose another."
        else
            return 0
        fi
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

# The cores and memory Docker can use: on Docker Desktop its VM, not the whole computer.
read_machine_size() {
    local memory_bytes
    read -r CORES memory_bytes <<<"$(docker info --format '{{.NCPU}} {{.MemTotal}}')"
    MEMORY_GIB=$((memory_bytes / GIB))
}

has_nvidia_gpu() {
    nvidia-smi -L >/dev/null 2>&1
}

# Sets GPU_WORKS (yes when Docker can pass an NVIDIA GPU to a container), GPU_GIB and GPU_FREE_GIB
# (the memory of the one with the most free, where Ollama puts the model; 0 when there is none or
# it is unknown) and GPU_LARGEST_GIB, which does not change with what other programs use. A GPU that
# the system cannot use sets GPU_PROBLEM.
read_gpu() {
    local output
    GPU_WORKS=no GPU_GIB=0 GPU_FREE_GIB=0 GPU_LARGEST_GIB=0 GPU_PROBLEM=
    has_nvidia_gpu || return 0
    if ! output=$("$REPO_ROOT/infra/gpu-memory.sh" 2>&1); then
        GPU_PROBLEM=$output
        return 0
    fi
    GPU_WORKS=yes
    # Rounded, because a card of 24 GB reports a little less.
    read -r GPU_GIB GPU_FREE_GIB GPU_LARGEST_GIB <<<"$(printf '%s\n' "$output" | awk -F, '
        $2 + 0 > free { total = $1 + 0; free = $2 + 0 }
        $1 + 0 > largest { largest = $1 + 0 }
        END { print int(total / 1024 + 0.5), int(free / 1024 + 0.5), int(largest / 1024 + 0.5) }')"
    [ "$GPU_GIB" -gt 0 ] || GPU_PROBLEM="its memory size is unknown"
    # The system's own model is not in its own way.
    GPU_FREE_GIB=$((GPU_FREE_GIB + $(own_model_on_gpu_gib)))
    [ "$GPU_FREE_GIB" -le "$GPU_GIB" ] || GPU_FREE_GIB=$GPU_GIB
}

# What the system's local model takes of the GPU now: 0 when it is not loaded (Ollama unloads it
# a few minutes after the last request) or not installed yet.
own_model_on_gpu_gib() {
    if [ ! -f .env ] || [ "$(env_value OLLAMA_GPU)" != yes ]; then
        printf 0
        return 0
    fi
    # NAME, ID, SIZE in two words, such as "6.5 GB", and PROCESSOR, such as "100% GPU"
    # or, for a model that is only partly there, "55%/45% CPU/GPU".
    { compose exec -T ollama ollama ps </dev/null 2>/dev/null || true; } |
        awk '/GPU/ && $4 == "GB" { n = split($5, percent, "/"); gb += $3 * percent[n] / 100 } END { print int(gb * 1e9 / 1073741824 + 0.5) }'
}

# Only the local model can use a GPU, so without it nothing is checked.
read_gpu_for_local_llm() {
    GPU_GIB=0 GPU_FREE_GIB=0 GPU_LARGEST_GIB=0 GPU_PROBLEM=
    [ "$LOCAL_LLM_GIB" -eq 0 ] || read_gpu
}

say_gpu_problem() {
    [ -n "$GPU_PROBLEM" ] || return 0
    say "This computer has an NVIDIA GPU, which would make the local model much faster, but"
    say "the system cannot use it: $GPU_PROBLEM"
    say "The model runs on the processor until this is fixed. On Linux, Docker usually needs the NVIDIA"
    say "Container Toolkit: https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html"
    say "Afterwards run ./setup.sh resize, and the model moves to the GPU."
    say ""
}

# value <NAME> <lines>: the value of NAME in what infra/sizing.sh printed.
value() {
    printf '%s\n' "$2" | sed -n "s/^$1=//p"
}

local_model_count() {
    printf '%s\n' "$LLM_MODELS" | grep -Eo '"provider" *: *"ollama"' | wc -l | tr -d ' '
}

# size_for <share> <people>, for this machine and the chosen local model: the size for the
# most of PEOPLE_CHOICES, up to that many people, that the share holds in full.
size_for() {
    local people size best=
    for people in $PEOPLE_CHOICES; do
        [ "$people" -le "$2" ] || break
        size=$(bash "$REPO_ROOT/infra/sizing.sh" "$CORES" "$MEMORY_GIB" "$LOCAL_LLM_GIB" "$1" "$people" "$GPU_FREE_GIB" "$(local_model_count)")
        if [ -z "$best" ] || [ "$(value LIGHT_WORKERS "$size")" -ge $((people * 2)) ]; then best=$size; fi
    done
    printf '%s\n' "$best"
}

# "1 questionnaire", "10 questionnaires".
count_of() {
    if [ "$1" -eq 1 ]; then printf '%s %s' "$1" "$2"; else printf '%s %s' "$1" "$3"; fi
}

runs_at_once() {
    printf '%s and %s' "$(count_of "$(value LIGHT_WORKERS "$1")" questionnaire questionnaires)" \
        "$(count_of "$(value HEAVY_WORKERS "$1")" "emotion analysis" "emotion analyses")"
}

ask_local_llm() {
    # The least the system needs with the local model.
    local needed suggested=n
    needed=$(value USED_GIB "$(bash "$REPO_ROOT/infra/sizing.sh" "$CORES" 1024 "$OLLAMA_GIB" small 1 0 1)")
    say "Questionnaires need a language model. A local one runs on this computer, so posts never"
    say "leave it. Without it, questionnaires need an outside provider, which is the next question."
    say "It uses about $OLLAMA_GIB GB of memory, and downloads about 5 GB when the system first starts."
    if [ "$MEMORY_GIB" -ge "$needed" ]; then
        suggested=y
        say "Recommended: yes. This computer has enough memory for it."
    else
        say "Recommended: no. With it the system needs $needed GB of memory, and it can use $MEMORY_GIB GB here."
    fi
    OLLAMA_MEM_LIMIT=${OLLAMA_GIB}g
    if ask_yes_no "Run a local language model?" "$suggested"; then
        LLM_MODELS=$LOCAL_MODELS
        LOCAL_LLM_GIB=$OLLAMA_GIB
    else
        LLM_MODELS='[]'
        LOCAL_LLM_GIB=0
    fi
}

ask_outside_llm_providers() {
    local reply name
    say "Questionnaires can also use models of an outside provider, each user with their own API"
    say "key there: openrouter or groq (each free up to a daily limit, or paid). Posts then"
    say "leave this machine: a run on such a model sends the authors' posts to that provider,"
    say "which may store them or train on them."
    say "Allow one only if your data may be sent there. You can change LLM_PROVIDERS in .env later."
    while :; do
        ask reply "Outside providers to allow, separated by spaces (Enter for none)" ""
        LLM_PROVIDERS=
        for name in ${reply//,/ }; do
            case " $OUTSIDE_LLM_PROVIDERS " in
                *" $name "*) LLM_PROVIDERS=${LLM_PROVIDERS:+$LLM_PROVIDERS,}$name ;;
                *)
                    say "There is no provider \"$name\". Choose from: $OUTSIDE_LLM_PROVIDERS."
                    continue 2
                    ;;
            esac
        done
        return 0
    done
}

describe_machine() {
    local gpu="no NVIDIA GPU"
    if [ "$GPU_GIB" -gt 0 ]; then
        gpu="an NVIDIA GPU with $GPU_GIB GB"
        [ "$GPU_FREE_GIB" -eq "$GPU_GIB" ] || gpu="$gpu ($GPU_FREE_GIB GB free now)"
        [ "$(value OLLAMA_GPU "$(size_for most "$CONCURRENT_PEOPLE")")" = yes ] ||
            gpu="$gpu, too little for the local model"
    elif has_nvidia_gpu; then
        gpu="an NVIDIA GPU that is not used"
    fi
    if uses_docker_desktop; then
        say "  Docker can use $CORES processor cores and $MEMORY_GIB GB of memory on this computer, which has $gpu."
    else
        say "  This computer has $CORES processor cores, $MEMORY_GIB GB of memory and $gpu."
    fi
}

share_name() {
    case "$1" in
        most) printf 'most of' ;;
        three-quarters) printf 'three quarters of' ;;
        balanced) printf 'about half of' ;;
        quarter) printf 'a quarter of' ;;
        small) printf 'as little as possible of' ;;
    esac
}

local_model_speed() {
    local authors
    authors=$(count_of "$(value OLLAMA_NUM_PARALLEL "$1")" author authors)
    if [ "$(value OLLAMA_GPU "$1")" = yes ]; then
        printf 'runs on the GPU, answers for %s at a time and uses about %s of its %s GB' \
            "$authors" "$(value USED_GPU_GIB "$1")" "$GPU_GIB"
    else
        printf 'runs on the processor and answers for %s at a time' "$authors"
    fi
}

say_share_option() {
    local number=$1 share=$2 size=$3 mark=$4 title fit="" cores rest
    case "$share" in
        most) title="Most of it" fit="Best when this computer is used only for this system." ;;
        three-quarters) title="Three quarters" ;;
        balanced) title="About half" fit="Best when other programs also run here." ;;
        quarter) title="A quarter" ;;
        small) title="As little as possible" fit="Best for trying the system, or for one or two people." ;;
    esac
    cores=$(value USED_CORES "$size")
    rest="The other $((CORES - cores)) cores stay free."
    [ $((CORES - cores)) -ne 1 ] || rest="The other core stays free."
    [ "$cores" -lt "$CORES" ] || rest="No core is kept free."
    say ""
    say "  $number) $title$mark"
    [ -z "$fit" ] || say "     $fit"
    say "     At the same time: up to $(runs_at_once "$size")."
    say "     Each emotion analysis gets $(count_of "$(value OMP_NUM_THREADS "$size")" core cores)."
    [ "$LOCAL_LLM_GIB" -eq 0 ] || say "     The local model $(local_model_speed "$size")."
    say "     Uses up to $(count_of "$cores" core cores) and about $(value USED_GIB "$size") GB of memory. $rest"
}

# offered_shares <people>: most always, and each smaller share that holds every part and
# takes less than the one before it.
offered_shares() {
    local share size cores gib last_cores last_gib
    size=$(size_for most "$1")
    last_cores=$(value USED_CORES "$size") last_gib=$(value USED_GIB "$size")
    printf 'most'
    for share in balanced small; do
        size=$(size_for "$share" "$1")
        cores=$(value USED_CORES "$size") gib=$(value USED_GIB "$size")
        [ "$(value FITS "$size")" = yes ] || continue
        [ "$cores" -le "$last_cores" ] && [ "$gib" -le "$last_gib" ] || continue
        [ "$cores" -lt "$last_cores" ] || [ "$gib" -lt "$last_gib" ] || continue
        printf ' %s' "$share"
        last_cores=$cores last_gib=$gib
    done
}

# other_shares <people> <the shares already on the list>: the amounts behind "Another amount",
# each only when it holds every part. A quarter must also be more than "As little as possible".
other_shares() {
    local share size smallest
    smallest=$(value USED_CORES "$(size_for small "$1")")
    for share in three-quarters quarter; do
        case " $2 " in *" $share "*) continue ;; esac
        size=$(size_for "$share" "$1")
        [ "$(value FITS "$size")" = yes ] && [ "$(value USED_CORES "$size")" -gt "$smallest" ] || continue
        printf '%s ' "$share"
    done
}

# ask_choice VAR <how many> <default, or empty for none>: a number from a list just shown.
ask_choice() {
    local _choice _numbers=1 _n
    for ((_n = 2; _n < $2; _n++)); do _numbers="$_numbers, $_n"; done
    _numbers="$_numbers or $2"
    while :; do
        if [ -n "$3" ]; then
            ask _choice "Press Enter for $3, or type $_numbers" ""
        else
            ask _choice "Type $_numbers" ""
        fi
        _choice=${_choice// /}
        _choice=${_choice:-$3}
        case "$_choice" in
            [1-9]) [ "$_choice" -le "$2" ] && break ;;
        esac
        say "Type $_numbers."
    done
    printf -v "$1" '%s' "$_choice"
}

# ask_other_share <shares>: sets RESOURCE_SHARE, or returns 1 when the owner goes back.
ask_other_share() {
    local share number=0 choice
    say ""
    say "Another amount:"
    for share in $1; do
        number=$((number + 1))
        say_share_option "$number" "$share" "$(size_for "$share" "$CONCURRENT_PEOPLE")" ""
    done
    say ""
    say "  $((number + 1))) Go back"
    say ""
    ask_choice choice "$((number + 1))" ""
    [ "$choice" -le "$number" ] || return 1
    # shellcheck disable=SC2086 # one argument per share
    set -- $1
    RESOURCE_SHARE=${!choice}
}

# ask_share <share> <word>: sets RESOURCE_SHARE. Enter takes the given share, which the word
# marks. When it is not offered here, Enter takes the smallest one, so that an owner who did
# not want the system to take everything never gives it more by pressing Enter.
ask_share() {
    local offered others share number default mark choice
    offered=$(offered_shares "$CONCURRENT_PEOPLE")
    # An amount chosen before from "Another amount" is on the list itself, so Enter keeps it.
    case " $(other_shares "$CONCURRENT_PEOPLE" "$offered")" in
        *" $1 "*)
            case "$1" in
                three-quarters) offered="most three-quarters${offered#most}" ;;
                quarter) offered="${offered% small} quarter small" ;;
            esac
            ;;
    esac
    others=$(other_shares "$CONCURRENT_PEOPLE" "$offered")
    case " $offered " in *" $1 "*) ;; *) set -- "${offered##* }" recommended ;; esac
    while :; do
        number=0 default=1
        say "How much of this computer may the system use?"
        say ""
        describe_machine
        say "  Your choice decides how many analyses can run at the same time. The others wait"
        say "  in line and start by themselves. It does not change the results of an analysis."
        say "  An emotion analysis with more cores can finish sooner."
        if [ "$LOCAL_LLM_GIB" -gt 0 ]; then
            say "  Questionnaires on the local model share it, so when several run at once, each is"
            say "  slower."
        fi
        for share in $offered; do
            number=$((number + 1)) mark=
            [ "$share" = "$1" ] && default=$number mark="   ($2)"
            say_share_option "$number" "$share" "$(size_for "$share" "$CONCURRENT_PEOPLE")" "$mark"
        done
        if [ -n "$others" ]; then
            number=$((number + 1))
            say ""
            say "  $number) Another amount"
            say "     Shows what you get before you choose."
        fi
        say ""
        ask_choice choice "$number" "$default"
        [ -n "$others" ] && [ "$choice" -eq "$number" ] || break
        ask_other_share "$others" && return 0
        say ""
    done
    # shellcheck disable=SC2086 # one argument per share
    set -- $offered
    RESOURCE_SHARE=${!choice}
}

# The sizes of PEOPLE_CHOICES that the chosen share holds in full, the first one always.
offered_people() {
    local people size
    printf '%s' "$DEFAULT_PEOPLE"
    [ "$RESOURCE_SHARE" = small ] && return 0
    for people in $PEOPLE_CHOICES; do
        [ "$people" -gt "$DEFAULT_PEOPLE" ] || continue
        size=$(size_for "$RESOURCE_SHARE" "$people")
        [ "$(value LIGHT_WORKERS "$size")" -ge $((people * 2)) ] || continue
        printf ' %s' "$people"
    done
}

# ask_people <the sizes to offer>: sets CONCURRENT_PEOPLE.
ask_people() {
    local people number=0 default=1 choice size
    say ""
    say "How many people may be running analyses at the same moment?"
    say ""
    say "  Count only people whose analyses are running, not everyone with an account or"
    say "  everyone looking at results. If more people start one, it waits in line."
    say ""
    for people in $1; do
        number=$((number + 1))
        [ "$people" -le "$CONCURRENT_PEOPLE" ] && default=$number
        size=$(size_for "$RESOURCE_SHARE" "$people")
        say "  $number) About $people: up to $(runs_at_once "$size") with $(count_of "$(value OMP_NUM_THREADS "$size")" core cores) each, $(value USED_GIB "$size") GB of memory"
    done
    say ""
    ask_choice choice "$number" "$default"
    # shellcheck disable=SC2086 # one argument per size
    set -- $1
    CONCURRENT_PEOPLE=${!choice}
}

# say_size_summary <size> <yes when no other share was offered>
say_size_summary() {
    local used light
    used=$(value USED_GIB "$1") light=$(value LIGHT_WORKERS "$1")
    say ""
    say "The system will use $(share_name "$RESOURCE_SHARE") this computer."
    [ "$2" = yes ] && say "There is no smaller choice here, because every part needs a minimum to work."
    say ""
    # Two at once per person (MAX_ACTIVE_JOBS_PER_USER).
    say "Up to $light questionnaires can run at once, enough for about $(count_of $((light / 2)) person people) running"
    say "analyses at the same moment. Any others wait in line."
    say ""
    if [ "$used" -gt "$MEMORY_GIB" ]; then
        say "  - When everything runs together it needs up to $used GB of memory, more than the"
        say "    $MEMORY_GIB GB here. The site works, but an analysis of a large dataset may be stopped"
        say "    for lack of memory. Run large ones one at a time, or give it more memory."
    elif [ $((MEMORY_GIB - used)) -ge 8 ]; then
        say "  - It takes only what it can use, so about $((MEMORY_GIB - used)) GB of memory stay free."
    fi
    if [ "$LOCAL_LLM_GIB" -gt 0 ]; then
        say "  - The local model $(local_model_speed "$1")."
        [ "$GPU_GIB" -eq 0 ] || [ "$(value OLLAMA_GPU "$1")" = yes ] ||
            say "    The GPU has $GPU_FREE_GIB of its $GPU_GIB GB free, too little for it."
    fi
    say "  - When no analysis runs, the processor is almost idle."
    say "  - You can change this at any time with: ./setup.sh resize"
    say ""
}

# ask_size <share> <people> <word>: the owner's choices, starting from the given ones, and
# the settings that follow from them. The word says what the given share is.
ask_size() {
    local size name reply prompt only=no people
    CONCURRENT_PEOPLE=$2
    if [ "$(offered_shares "$2")" = most ]; then
        RESOURCE_SHARE=most only=yes
    else
        ask_share "$1" "$3"
    fi
    while :; do
        size=$(size_for "$RESOURCE_SHARE" "$CONCURRENT_PEOPLE")
        people=$(offered_people)
        say_size_summary "$size" "$only"
        case "$only $people" in
            "yes $DEFAULT_PEOPLE") prompt="Press Enter to accept" ;;
            "no $DEFAULT_PEOPLE") prompt="Press Enter to accept, or b to go back" ;;
            yes*) prompt="Press Enter to accept, or p to let more analyses run at once" ;;
            *) prompt="Press Enter to accept, b to go back, or p to let more analyses run at once" ;;
        esac
        ask reply "$prompt" ""
        reply=${reply// /}
        [ -n "$reply" ] || break
        case "$only $reply" in
            "no b") say "" && ask_share "$1" "$3" ;;
            *" p") [ "$people" = "$DEFAULT_PEOPLE" ] || ask_people "$people" ;;
        esac
    done
    for name in $SIZE_SETTINGS; do
        printf -v "$name" '%s' "$(value "$name" "$size")"
    done
    SIZED_FOR="$CORES cores, $MEMORY_GIB GiB"
    [ "$GPU_LARGEST_GIB" -eq 0 ] || SIZED_FOR="$SIZED_FOR, GPU $GPU_LARGEST_GIB GiB"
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
    while :; do
        ask SMTP_HOST "SMTP server (e.g. smtp.gmail.com)"
        [[ "$SMTP_HOST" =~ ^[A-Za-z0-9.-]+$ ]] && break
        say "That is not a server name."
    done
    ask_number SMTP_PORT "SMTP port (587 for STARTTLS, 465 for TLS)" 587
    # Written to .env in single quotes, which cannot hold a single quote.
    while :; do
        ask SMTP_USER "SMTP user name (usually the email address)"
        case "$SMTP_USER" in *"'"*) say "It cannot contain a ' character." ;; *) break ;; esac
    done
    while :; do
        ask_secret SMTP_PASSWORD "SMTP password (not shown; for Gmail an app password)"
        case "$SMTP_PASSWORD" in *"'"*) say "It cannot contain a ' character." ;; *) break ;; esac
    done
}

BACKUP_SCRIPT="$REPO_ROOT/infra/backup-db.sh"

ask_backup() {
    say "The nightly backup dumps the database at 03:00 into ~/backups/postgres in your home"
    say "and keeps 7 days (infra/README.md, Backups). It runs from your user's crontab, so it"
    say "needs no sudo."
    if ask_yes_no "Turn on the nightly backup?" y; then
        BACKUP=yes
        command -v crontab >/dev/null ||
            problem "crontab is missing, so the backup cannot be scheduled. On Ubuntu: sudo apt install cron."
    else
        BACKUP=no
    fi
}

# The script's path as cron needs it: single-quoted for spaces, and % escaped, which cron
# would otherwise turn into a newline.
cron_backup_command() {
    printf "'%s'" "$BACKUP_SCRIPT" | sed 's/%/\\%/g'
}

backup_scheduled() {
    (crontab -l 2>/dev/null || true) | grep -v '^[[:space:]]*#' | grep -Fq "$(cron_backup_command)"
}

# What infra/README.md (Backups, Install once) says: one run by hand, which also creates
# the log's folder, then the crontab line.
turn_on_backup() {
    say ""
    say "Turning on the nightly backup: a first dump now, then the crontab line."
    case "$BACKUP_SCRIPT" in
        *"'"*)
            warn "the folder's path contains a ' character, which the crontab line cannot hold. Add the line by hand, as Backups in infra/README.md says."
            return 0
            ;;
    esac
    "$BACKUP_SCRIPT" </dev/null ||
        warn "the first dump failed (reason above); the crontab line is added anyway, so check its log tomorrow."
    if backup_scheduled; then
        say "The backup is already in your crontab."
        return 0
    fi
    local current
    # Read before writing: the new crontab replaces the old one.
    current=$(crontab -l 2>/dev/null || true)
    # shellcheck disable=SC2016 # cron expands $HOME when it runs the line
    { [ -z "$current" ] || printf '%s\n' "$current"
      printf '0 3 * * * %s >> $HOME/backups/postgres/backup.log 2>&1\n' "$(cron_backup_command)"; } | crontab -
    say "Scheduled for 03:00 every night. Its log: ~/backups/postgres/backup.log"
}

report_backup() {
    if [ "$mode" = local ]; then
        say "Backups of a local installation are your job: see Backups in docs/deployment.md."
    elif command -v crontab >/dev/null && backup_scheduled; then
        say "Nightly backup: scheduled in your crontab (log: ~/backups/postgres/backup.log)."
    else
        say "Nightly backup: not scheduled. To turn it on, see Backups in infra/README.md."
    fi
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
            say "UPDATE_CHANNEL=$(update_channel)"
            say "POSTGRES_PORT=$POSTGRES_PORT"
            say "POSTGRES_USER=postgres"
            say "POSTGRES_PASSWORD=$(random_secret 32)"
            say "POSTGRES_DB=social_analysis"
            say "POSTGRES_APP_USER=app"
            say "POSTGRES_APP_PASSWORD=$(random_secret 32)"
            say "JWT_SECRET=$(random_secret 48)"
            say "API_KEYS_SECRET=$(random_secret 48)"
            say "LIGHT_WORKERS=$LIGHT_WORKERS"
            say "HEAVY_WORKERS=$HEAVY_WORKERS"
            say "HEAVY_WORKER_MEM_LIMIT=$HEAVY_WORKER_MEM_LIMIT"
            say "OMP_NUM_THREADS=$OMP_NUM_THREADS"
            say "OLLAMA_NUM_THREADS=$OLLAMA_NUM_THREADS"
            say "OLLAMA_GPU=$OLLAMA_GPU"
            say "OLLAMA_NUM_PARALLEL=$OLLAMA_NUM_PARALLEL"
            say "CPU_SET=$CPU_SET"
            say "POSTGRES_MAX_CONNECTIONS=$POSTGRES_MAX_CONNECTIONS"
            say "RESOURCE_SHARE=$RESOURCE_SHARE"
            say "CONCURRENT_PEOPLE=$CONCURRENT_PEOPLE"
            say "SIZED_FOR='$SIZED_FOR'"
            # A JSON list: in single quotes, which keep its double quotes.
            say "LLM_MODELS='$LLM_MODELS'"
            # The outside providers users may send posts to; empty for none.
            say "LLM_PROVIDERS=$LLM_PROVIDERS"
            # Used only when LLM_MODELS names an ollama model.
            say "OLLAMA_MEM_LIMIT=$OLLAMA_MEM_LIMIT"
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
                # The ollama service; docker-compose.prod.yml sets it on a server.
                say "OLLAMA_URL=http://ollama:11434"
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

# An installation from before API_KEYS_SECRET existed gets one on its next update. A value that
# is there is never replaced: it encrypts the users' saved LLM API keys.
has_api_keys_secret() {
    [ -n "$(env_value API_KEYS_SECRET)" ]
}

add_missing_api_keys_secret() {
    has_api_keys_secret && return 0
    local secret
    secret=$(random_secret 48) || die "openssl could not generate API_KEYS_SECRET."
    # Appended in place, which keeps the file's owner and permissions. The empty line keeps a
    # last line without a newline apart.
    printf '\n%s\n%s\n' "# Added by ./setup.sh on $(date +%Y-%m-%d); encrypts the users' LLM API keys." \
        "API_KEYS_SECRET=$secret" >>.env ||
        die "could not add API_KEYS_SECRET to .env (reason above)."
    say "Added a generated API_KEYS_SECRET to .env: it encrypts the LLM API keys users save."
    say "Keep it with your copy of .env; without it, users would have to enter their keys again."
}

# set_env <NAME> <value> <file>: replaces the value where it stands, or adds it at the end.
set_env() {
    local text
    text=$(NAME=$1 VALUE=$2 awk '
        index($0, ENVIRON["NAME"] "=") == 1 { if (!done) print ENVIRON["NAME"] "=" ENVIRON["VALUE"]; done = 1; next }
        { print }
        END { if (!done) print ENVIRON["NAME"] "=" ENVIRON["VALUE"] }' "$3")
    # Written in place, which keeps the file's owner and permissions.
    printf '%s\n' "$text" >"$3"
}

save_size() {
    cp -p .env .env.before-resize
    local name
    for name in $SIZE_SETTINGS RESOURCE_SHARE CONCURRENT_PEOPLE; do
        set_env "$name" "${!name}" .env
    done
    set_env SIZED_FOR "'$SIZED_FOR'" .env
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
    uses_local_llm &&
        say "It also waits for the local model, which downloads (about 5 GB) on the first start."
    if [ "$mode" = server ]; then
        # The same deploy as our own server, with its checks of .env. update_code already
        # chose the code, so deploy.sh must not pull.
        SKIP_GIT_PULL=1 "$REPO_ROOT/infra/deploy.sh" </dev/null
        return 0
    fi
    APP_VERSION=$("$REPO_ROOT/infra/app-version.sh")
    export APP_VERSION
    if ! compose up -d --build --wait </dev/null; then
        die "the services did not start (error above). Each service's log says why: docker compose ${LOCAL_FILES[*]} logs --tail=50. If a setting is wrong (LOCAL_PORT for a port that is busy, a worker value), change that line in .env and run ./setup.sh again. Do not delete .env: the database keeps the passwords in it."
    fi
    # Every build leaves the previous images untagged.
    docker image prune -f >/dev/null
}

# From .env, or on a first run from the environment (UPDATE_CHANNEL=main ./setup.sh).
update_channel() {
    local channel=${UPDATE_CHANNEL:-}
    [ -f .env ] && channel=$(env_value UPDATE_CHANNEL)
    printf '%s' "${channel:-releases}"
}

# Brings the code up to date and, if that changed anything, restarts with the new setup.sh,
# so an update always runs the updated script.
update_code() {
    local channel
    channel=$(update_channel)
    case " $UPDATE_CHANNELS " in
        *" $channel "*) ;;
        *) die "UPDATE_CHANNEL is \"$channel\". It can be: $UPDATE_CHANNELS." ;;
    esac
    if [ "$channel" = releases ]; then
        move_to_newest_release
        return 0
    fi
    # After a version the checkout is on no branch, and would silently never update.
    if git rev-parse --git-dir >/dev/null 2>&1 && ! git symbolic-ref --quiet HEAD >/dev/null; then
        die "UPDATE_CHANNEL is \"main\", but the code here is not on a branch, so it cannot update. Run git checkout main, then start setup.sh again the same way."
    fi
    pull_branch
}

# A version is a tag such as v1.2.0, which publishing a GitHub release creates.
newest_release() {
    git tag --list 'v[0-9]*' --sort=-v:refname | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | head -n 1 || true
}

move_to_newest_release() {
    if ! git remote get-url origin >/dev/null 2>&1; then
        say "This folder is not a git clone with a remote, so the code stays as it is."
        return 0
    fi
    # --force: a tag that was moved would otherwise fail this and every later update.
    git fetch --quiet --force --tags origin || die "could not get the list of versions (reason above)."
    local tag
    tag=$(newest_release)
    if [ -z "$tag" ]; then
        say "No version has been released yet, so this uses the newest code."
        pull_branch
        return 0
    fi
    if [ "$(git rev-parse HEAD)" = "$(git rev-parse "$tag^{commit}")" ]; then
        say "The code is at the newest version, ${tag#v}."
        return 0
    fi
    # Only forward: the database may already have migrations that the version lacks. A first
    # run has no database yet.
    if [ -f .env ] && ! git merge-base --is-ancestor HEAD "$tag"; then
        say "The code here has changes that the newest version, ${tag#v}, does not have, so it stays"
        say "as it is. It moves to the first version that has them."
        return 0
    fi
    git -c advice.detachedHead=false checkout --quiet "$tag" ||
        die "could not move to version ${tag#v} (reason above). Changed files in this folder block updates; undo the changes and run ./setup.sh again."
    say "The code is now at version ${tag#v}; running its setup.sh."
    exec bash "$REPO_ROOT/setup.sh"
}

pull_branch() {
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
    if [ "$(env_value TLS_CERT_MODE)" = own ]; then
        say "Everything else is installed and running, but nginx has not turned on HTTPS: it"
        say "cannot find or read the certificate files. Check TLS_CERT_DIR, TLS_CERT_FILE and"
        say "TLS_KEY_FILE in .env, then run ./setup.sh again. nginx's log says what it found:"
        say "    docker compose ${SERVER_FILES[*]} logs nginx | grep tls.sh"
        exit 1
    fi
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
    report_backup
    if [ "$mode" = local ]; then
        local args
        args=$(compose_args | xargs)
        say "It starts again by itself when Docker starts. To stop it:"
        say "    docker compose $args stop"
        say "and to start it again without updating:"
        say "    docker compose $args up -d"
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
        check_ports_free 80 443 "$API_PORT" "$POSTGRES_PORT"
    fi
    stop_if_problems
    check_no_previous_installation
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
    read_machine_size
    say ""
    ask_local_llm
    say ""
    ask_outside_llm_providers
    say ""
    read_gpu_for_local_llm
    say_gpu_problem
    # Local mode is usually someone's own computer, which other programs need too.
    if [ "$mode" = local ]; then
        ask_size balanced "$DEFAULT_PEOPLE" recommended
    else
        ask_size most "$DEFAULT_PEOPLE" recommended
    fi
    say ""
    ask_smtp
    if [ "$mode" = server ]; then
        say ""
        ask_backup
        stop_if_problems
    fi

    say ""
    write_env
    prepare_data_dirs
    start_stack
    choose_features
    create_first_admin
    [ "${BACKUP:-no}" = yes ] && turn_on_backup
    [ "$mode" = server ] && wait_for_https
    finish
}

update() {
    say "Updating the existing installation ($mode mode). The settings and secrets in .env stay as they are;"
    say "to change a setting, edit .env and run ./setup.sh again."
    update_code
    check_docker
    has_api_keys_secret || check_openssl
    if [ "$mode" = server ]; then
        check_ubuntu_lts
        check_sudo
    elif needs_chown; then
        check_sudo
    fi
    stop_if_problems
    check_cores_exist
    check_gpu_works
    add_missing_api_keys_secret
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
    suggest_resize
}

# One line when the machine is no longer the one the sizes were chosen for. Memory may differ
# a little after an update of the system, so only a change of over an eighth counts.
suggest_resize() {
    local old_cores old_gib old_gpu_gib difference
    # Such as "64 cores, 256 GiB, GPU 24 GiB".
    read -r old_cores _ old_gib _ _ old_gpu_gib _ <<<"$(env_value SIZED_FOR)"
    [ -n "$old_gib" ] || return 0
    read_machine_size
    difference=$((MEMORY_GIB > old_gib ? MEMORY_GIB - old_gib : old_gib - MEMORY_GIB))
    GPU_LARGEST_GIB=0
    ! uses_local_llm || read_gpu
    [ "$CORES" -eq "$old_cores" ] && [ $((difference * 8)) -le "$old_gib" ] &&
        [ "$GPU_LARGEST_GIB" -eq "${old_gpu_gib:-0}" ] && return 0
    say "This computer changed since the system was sized for it. To fit it again: ./setup.sh resize"
}

say_change() {
    local old=${2:-not set}
    [ "$old" = "$3" ] && return 0
    printf '  %-50s %s -> %s\n' "$1" "$old" "$3"
}

cores_in_use() {
    if [ -n "$1" ]; then printf '%s' "$((${1#0-} + 1))"; else printf 'all'; fi
}

# Docker refuses to start a container on cores that the machine does not have.
check_cores_exist() {
    local cpu_set
    cpu_set=$(env_value CPU_SET)
    [ -n "$cpu_set" ] || return 0
    read_machine_size
    [ "$(cores_in_use "$cpu_set")" -le "$CORES" ] ||
        die "the system is set to use $(cores_in_use "$cpu_set") processor cores, and Docker has only $CORES here now. Fit it to this computer again with: ./setup.sh resize"
}

# Docker refuses to start the local model with a GPU that it cannot pass.
check_gpu_works() {
    uses_local_llm && [ "$(env_value OLLAMA_GPU)" = yes ] || return 0
    read_gpu
    [ "$GPU_WORKS" = yes ] ||
        die "the local model is set to use the GPU, and Docker cannot use one here now: ${GPU_PROBLEM:-no NVIDIA GPU was found}. Fix the GPU, or fit the system to this computer without it: ./setup.sh resize"
}

# A memory limit of Docker, such as 7g, 7.5g or 7000m, in whole GiB, rounded up.
limit_in_gib() {
    printf '%s\n' "$1" | awk '{
        n = tolower($0) + 0
        if (tolower($0) ~ /m/) n /= 1024
        else if (tolower($0) ~ /k/) n /= 1048576
        else if (tolower($0) !~ /g/) n /= 1073741824
        print (n == int(n)) ? n : int(n) + 1
    }'
}

resize() {
    local restart='./setup.sh' share people word=now name changed=no
    # Also for a server whose .env was written by hand, without SETUP_MODE.
    mode=$(env_value SETUP_MODE)
    if [ -z "$mode" ] && [ -n "$(env_value SITE_DOMAIN)" ]; then
        mode=server restart='./infra/deploy.sh'
    fi
    case "$mode" in local | server) ;; *) die "this folder has no installation to resize. Run ./setup.sh first." ;; esac
    check_docker
    stop_if_problems
    read_machine_size
    LOCAL_LLM_GIB=0 LLM_MODELS=$(grep -E '^LLM_MODELS=' .env | tail -n 1 || true)
    if uses_local_llm; then
        # The owner may have raised it for a larger model.
        LOCAL_LLM_GIB=$(limit_in_gib "$(env_value OLLAMA_MEM_LIMIT)")
    fi
    read_gpu_for_local_llm
    say_gpu_problem
    share=$(env_value RESOURCE_SHARE) people=$(env_value CONCURRENT_PEOPLE)
    case "$share" in most | three-quarters | balanced | quarter | small) ;; *) share=most word=recommended ;; esac
    case " $PEOPLE_CHOICES " in *" ${people:-none} "*) ;; *) people=$DEFAULT_PEOPLE ;; esac
    ask_size "$share" "$people" "$word"

    for name in $SIZE_SETTINGS; do
        [ "$(env_value "$name")" = "${!name}" ] || changed=yes
    done
    say ""
    if [ "$changed" = no ]; then
        save_size
        say "The system already has these sizes, so nothing changes."
        return 0
    fi
    say "What changes:"
    say_change "Questionnaires at the same time" "$(env_value LIGHT_WORKERS)" "$LIGHT_WORKERS"
    say_change "Emotion analyses at the same time" "$(env_value HEAVY_WORKERS)" "$HEAVY_WORKERS"
    say_change "Most memory for each emotion analysis" "$(env_value HEAVY_WORKER_MEM_LIMIT)" "$HEAVY_WORKER_MEM_LIMIT"
    say_change "Processor cores for each emotion analysis" "$(env_value OMP_NUM_THREADS)" "$OMP_NUM_THREADS"
    say_change "Processor cores for the local model (0: automatic)" "$(env_value OLLAMA_NUM_THREADS)" "$OLLAMA_NUM_THREADS"
    say_change "Local model on the GPU" "$(env_value OLLAMA_GPU)" "$OLLAMA_GPU"
    say_change "Authors the local model answers for at a time" "$(env_value OLLAMA_NUM_PARALLEL)" "$OLLAMA_NUM_PARALLEL"
    say_change "Connections to the database" "$(env_value POSTGRES_MAX_CONNECTIONS)" "$POSTGRES_MAX_CONNECTIONS"
    say_change "Processor cores the system may use" "$(cores_in_use "$(env_value CPU_SET)")" "$(cores_in_use "$CPU_SET")"
    say ""
    ask_yes_no "Save these changes?" y || { say "Nothing was changed."; return 0; }
    save_size
    say "Saved in .env. The file from before is in .env.before-resize."
    say ""
    say "The changes start to work when the system restarts. A restart stops analyses that are"
    say "running. Each keeps what it finished, and someone has to press Resume run on its page."
    if ask_yes_no "Restart now?" n; then
        start_stack
        say "Done. The system runs with the new sizes."
    else
        say "To restart later: $restart, which also updates the system."
    fi
}

main() {
    cd "$REPO_ROOT"
    case "${1:-}" in
        "") ;;
        resize)
            [ -f .env ] || die "this folder has no installation to resize. Run ./setup.sh first."
            resize
            return 0
            ;;
        *) die "unknown command \"$1\". Run ./setup.sh to install or update, or ./setup.sh resize." ;;
    esac
    if [ ! -f .env ]; then
        # Only when there is surely no earlier installation: its database may be newer than the
        # newest version. Otherwise install stops and says what is missing.
        local volume
        if volume=$(previous_database_volume 2>/dev/null) && [ -z "$volume" ] && [ -z "$(ls -A data 2>/dev/null)" ]; then
            update_code
        fi
        install
        return 0
    fi
    mode=$(env_value SETUP_MODE)
    case "$mode" in
        local | server) update ;;
        *) die ".env exists but was not written by ./setup.sh (it has no SETUP_MODE). If this folder already runs the system with it, keep it: check it has every setting in .env.example and infra/README.md, add SETUP_MODE=local or SETUP_MODE=server, and run ./setup.sh again. Moving it away to start over does not work once this folder has a database. $KEEP_ENV_ADVICE" ;;
    esac
}

# In a function, so bash has read the whole file before an update can replace it.
main "$@"
