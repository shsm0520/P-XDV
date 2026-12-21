#!/bin/bash
set -euo pipefail
export PXDV_DB_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
export APP_PORT=0 APP_BIND=127.0.0.1
project="pxdv-ci-$(python3 -c 'import secrets; print(secrets.token_hex(8))')"
dc() { docker compose -p "$project" -f compose.prod.yaml "$@"; }
trap 'dc down --volumes' EXIT
dc up -d --no-build --pull never --wait --wait-timeout 150
dc exec -T backend python - < ci/test.py
