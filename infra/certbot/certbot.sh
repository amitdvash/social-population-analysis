#!/bin/sh
# Entrypoint of the certbot container (docker-compose.prod.yml). With TLS_CERT_MODE=letsencrypt
# it issues the first certificate for SITE_DOMAIN and then renews it; nginx notices the new
# files and reloads itself (infra/nginx/tls.sh). With TLS_CERT_MODE=own it does nothing.
set -eu

webroot=/var/www/certbot

# sleep in the background and wait, so docker stop's SIGTERM ends the container at once:
# as PID 1 the shell would otherwise ignore it until the sleep ends.
trap 'exit 0' TERM INT
pause() {
    sleep "$1" &
    wait $!
}

if [ "${TLS_CERT_MODE:-}" != letsencrypt ]; then
    echo "TLS_CERT_MODE is not letsencrypt: the certificate is not managed here"
    while :; do pause 86400; done
fi
: "${LETSENCRYPT_EMAIL:?TLS_CERT_MODE=letsencrypt needs LETSENCRYPT_EMAIL in .env}"

# Let's Encrypt allows only a few failed validations per hour, so before asking, check that
# nginx already serves this webroot (it starts after the api is healthy, which takes minutes).
nginx_serves_webroot() {
    token="selfcheck-$$"
    mkdir -p "$webroot/.well-known/acme-challenge"
    echo "$token" > "$webroot/.well-known/acme-challenge/$token"
    answer=$(wget -qO- "http://nginx/.well-known/acme-challenge/$token" 2>/dev/null || true)
    rm -f "$webroot/.well-known/acme-challenge/$token"
    [ "$answer" = "$token" ]
}

while [ ! -e "/etc/letsencrypt/live/$SITE_DOMAIN/fullchain.pem" ]; do
    if ! nginx_serves_webroot; then
        echo "Waiting for nginx to serve the ACME challenge on port 80"
        pause 10
        continue
    fi
    if certbot certonly --webroot -w "$webroot" -d "$SITE_DOMAIN" \
        --email "$LETSENCRYPT_EMAIL" --agree-tos --no-eff-email --non-interactive; then
        break
    fi
    # Usually DNS that does not point here yet, or port 80 closed to the internet.
    echo "The first certificate for $SITE_DOMAIN failed (reason above); next try in an hour" >&2
    pause 3600
done

# certbot renew does nothing until a certificate is within its renewal window, and reuses
# the webroot saved at issue.
while :; do
    certbot renew --non-interactive || echo "Renewal failed (reason above); next try in 12 hours" >&2
    pause 43200
done
