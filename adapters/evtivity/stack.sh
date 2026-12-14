#!/usr/bin/env bash
# Builds, starts and stops EVtivity CSMS (API, OCPP server, worker, PostgreSQL, Redis) set up for the tzi-OCTT tests.
#
#   adapters/evtivity/stack.sh build   # build the images from the checkout (up does it too, on first use)
#   adapters/evtivity/stack.sh up      # start, and wait until the API and the OCPP server are healthy; also the
#                                      # file receiver of the dev tools, the log server of the GetLog tests
#   adapters/evtivity/stack.sh down    # stop (the database stays, in the Docker volume evtivity_pgdata)
#   adapters/evtivity/stack.sh logs    # follow the OCPP server and API logs
#   adapters/evtivity/stack.sh ps
#
# EVTIVITY_DIR is the evtivity-csms checkout; the default is ../evtivity-csms next to tzi-OCTT.
set -euo pipefail

ADAPTER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TZI_OCTT_DIR="$(cd "$ADAPTER_DIR/../.." && pwd)"
EVTIVITY_DIR="${EVTIVITY_DIR:-$(dirname "$TZI_OCTT_DIR")/evtivity-csms}"
RUNTIME_DIR="$ADAPTER_DIR/.runtime"
export TZI_OCTT_ADAPTER_DIR="$ADAPTER_DIR"

if [[ ! -f "$EVTIVITY_DIR/docker-compose.yml" ]]; then
  echo "No evtivity-csms checkout at $EVTIVITY_DIR. Clone it, or set EVTIVITY_DIR:" >&2
  echo "  git clone --branch v0.1.53 https://github.com/EVtivity/evtivity-csms $EVTIVITY_DIR" >&2
  exit 1
fi

# EVtivity's compose file has no default for its JWT secret and its settings key. They are made once and kept:
# the database holds settings encrypted with SETTINGS_ENCRYPTION_KEY.
prepare_env() {
  local env_file="$RUNTIME_DIR/compose.env"
  mkdir -p "$RUNTIME_DIR"
  if [[ ! -f "$env_file" ]]; then
    (
      umask 077
      printf 'JWT_SECRET=%s\nSETTINGS_ENCRYPTION_KEY=%s\n' "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" \
        > "$env_file"
    )
  fi
}

# The certificates of certs/, as the OCPP server reads them: the EC server certificate with the CA after it, its key,
# and the CA, which issues the stations' client certificates.
prepare_certs() {
  local dir="$RUNTIME_DIR/certs"
  mkdir -p "$dir"
  cp "$TZI_OCTT_DIR/certs/server.key" "$TZI_OCTT_DIR/certs/ca.pem" "$dir/"
  cat "$TZI_OCTT_DIR/certs/server.pem" "$TZI_OCTT_DIR/certs/ca.pem" > "$dir/server-chain.pem"
}

compose() {
  docker compose --env-file "$RUNTIME_DIR/compose.env" \
    -f "$EVTIVITY_DIR/docker-compose.yml" -f "$ADAPTER_DIR/docker-compose.override.yml" "$@"
}

prepare_env
case "${1:-up}" in
  build) compose build migrate api ocpp worker ;;
  up)
    prepare_certs
    compose up -d --wait api ocpp worker test-system-ports file-receiver
    # The port forwarder shares the network of the ocpp container, and a restart of that container cuts it off:
    # restart it, so that it forwards in the network of the ocpp container that runs now.
    compose restart test-system-ports
    echo "EVtivity is up: REST API http://localhost:7102 (Swagger /docs), WebSocket 7103 (security profile 1)," \
      "8443 (profiles 2 and 3), log server 7112 (HTTP) and 7113 (HTTPS)"
    ;;
  # The file receiver belongs to the tools profile of EVtivity's compose file, which down and ps leave out unless it
  # is named.
  down) compose --profile tools down ;;
  logs) compose logs -f ocpp api ;;
  ps) compose --profile tools ps ;;
  *) echo "usage: $0 build|up|down|logs|ps" >&2; exit 2 ;;
esac
