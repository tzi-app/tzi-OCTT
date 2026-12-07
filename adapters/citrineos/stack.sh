#!/usr/bin/env bash
# Starts and stops CitrineOS (server, PostgreSQL, RabbitMQ, Hasura) set up for the tzi-OCTT tests.
#
#   adapters/citrineos/stack.sh up      # start, and wait until CitrineOS and Hasura are healthy
#   adapters/citrineos/stack.sh down    # stop (the database stays, in the citrineos-core checkout)
#   adapters/citrineos/stack.sh logs    # follow the CitrineOS server log
#   adapters/citrineos/stack.sh ps
#
# CITRINEOS_DIR is the citrineos-core checkout; the default is ../citrineos-core next to tzi-OCTT.
set -euo pipefail

ADAPTER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TZI_OCTT_DIR="$(cd "$ADAPTER_DIR/../.." && pwd)"
CITRINEOS_DIR="${CITRINEOS_DIR:-$(dirname "$TZI_OCTT_DIR")/citrineos-core}"
export TZI_OCTT_ADAPTER_DIR="$ADAPTER_DIR"

if [[ ! -f "$CITRINEOS_DIR/docker-compose.yml" ]]; then
  echo "No citrineos-core checkout at $CITRINEOS_DIR. Clone it, or set CITRINEOS_DIR:" >&2
  echo "  git clone --branch v2.1.0 https://github.com/citrineos/citrineos-core $CITRINEOS_DIR" >&2
  exit 1
fi

compose() {
  docker compose -f "$CITRINEOS_DIR/docker-compose.yml" -f "$ADAPTER_DIR/docker-compose.override.yml" "$@"
}

# The certificates of certs/, as CitrineOS reads them: the EC server certificate for ports 8443 and 8444, the RSA one
# for 8445 and 8446 (CitrineOS takes one certificate per port; see the README, "Server certificates: EC and RSA").
# Each chain has the CA as its second certificate: CitrineOS signs the certificate signing requests of the stations
# with it and ca.key (TC_A_11 - TC_A_14).
prepare_certs() {
  local dir="$ADAPTER_DIR/.runtime/certs"
  mkdir -p "$dir"
  cp "$TZI_OCTT_DIR/certs/server.key" "$TZI_OCTT_DIR/certs/server_rsa.key" "$TZI_OCTT_DIR/certs/ca.pem" \
    "$TZI_OCTT_DIR/certs/ca.key" "$dir/"
  cat "$TZI_OCTT_DIR/certs/server.pem" "$TZI_OCTT_DIR/certs/ca.pem" > "$dir/server-chain.pem"
  cat "$TZI_OCTT_DIR/certs/server_rsa.pem" "$TZI_OCTT_DIR/certs/ca.pem" > "$dir/server_rsa-chain.pem"
}

case "${1:-up}" in
  up)
    prepare_certs
    compose up -d --wait citrine graphql-engine test-system-ports
    # The port forwarder shares the network of the citrine container, and a restart of that container cuts it off:
    # restart it, so that it forwards in the network of the citrine container that runs now.
    compose restart test-system-ports
    echo "CitrineOS is up: REST API http://localhost:8080 (Swagger /docs), WebSocket 8082 (SP1), 8443 (SP2), 8444 (SP3)," \
      "8445 (SP2, RSA certificate), 8446 (SP3, RSA certificate)"
    ;;
  down) compose down ;;
  logs) compose logs -f citrine ;;
  ps) compose ps ;;
  *) echo "usage: $0 up|down|logs|ps" >&2; exit 2 ;;
esac
