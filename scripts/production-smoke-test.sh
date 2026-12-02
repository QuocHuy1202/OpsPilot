#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:18000}"

curl -fsS "${BASE_URL}/health/live" | grep -q '"status":"ok"'
curl -fsS "${BASE_URL}/health/ready" | grep -q '"status":"ready"'
echo "Production smoke test PASSED against ${BASE_URL}"
