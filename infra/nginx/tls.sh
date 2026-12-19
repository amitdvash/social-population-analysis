#!/bin/sh
# Run by the nginx image's entrypoint, after it rendered the templates into conf.d/.
# Points nginx at the certificate of TLS_CERT_MODE, and enables the HTTPS server only once
# that certificate exists, so a new server can answer the first ACME challenge on port 80.
# Then it reloads nginx whenever the certificate changes (first issue, renewal, a replaced
# file), so no container needs the Docker socket to reload it.
set -eu

me=$(basename "$0")

case "${TLS_CERT_MODE:-}" in
    letsencrypt)
        cert="/etc/letsencrypt/live/$SITE_DOMAIN/fullchain.pem"
        key="/etc/letsencrypt/live/$SITE_DOMAIN/privkey.pem"
        ;;
    own)
        cert="/etc/nginx/own-cert/${TLS_CERT_FILE:?TLS_CERT_MODE=own needs TLS_CERT_FILE in .env}"
        key="/etc/nginx/own-cert/${TLS_KEY_FILE:?TLS_CERT_MODE=own needs TLS_KEY_FILE in .env}"
        if [ ! -r "$cert" ] || [ ! -r "$key" ]; then
            echo "$me: TLS_CERT_FILE or TLS_KEY_FILE is not a file under TLS_CERT_DIR" >&2
            exit 1
        fi
        ;;
    *)
        echo "$me: TLS_CERT_MODE must be letsencrypt or own, not '${TLS_CERT_MODE:-}'" >&2
        exit 1
        ;;
esac

mkdir -p /etc/nginx/tls /etc/nginx/https-enabled
ln -sf "$cert" /etc/nginx/tls/fullchain.pem
ln -sf "$key" /etc/nginx/tls/privkey.pem

enable_https_if_certificate_exists() {
    if [ -r "$cert" ] && [ -r "$key" ]; then
        ln -sf /etc/nginx/conf.d/https/site.conf /etc/nginx/https-enabled/site.conf
    else
        echo "$me: no certificate for $SITE_DOMAIN yet, serving port 80 only until certbot issues it"
    fi
}

certificate_fingerprint() {
    cat "$cert" "$key" 2>/dev/null | md5sum
}

enable_https_if_certificate_exists

# Polls instead of being told: the certificate is written by another container (certbot) or
# by the host. A minute is quick enough for the first issue and costs nothing. certbot
# replaces the two files one after the other, so a reload in between can fail on a
# mismatched pair; nginx then keeps the running config, and the next poll sees the second
# file change and reloads again.
(
    last=$(certificate_fingerprint)
    while sleep 60; do
        current=$(certificate_fingerprint)
        [ "$current" = "$last" ] && continue
        last=$current
        enable_https_if_certificate_exists
        echo "$me: certificate changed, reloading nginx"
        nginx -s reload || echo "$me: reload failed, nginx keeps the previous certificate" >&2
    done
) &
