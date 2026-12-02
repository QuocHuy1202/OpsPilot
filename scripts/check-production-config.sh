#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${ENV_FILE:-.env.production}"
if [ ! -f "$ENV_FILE" ]; then
  echo "FAIL: Missing $ENV_FILE"
  exit 1
fi

if grep -q "CHANGE_ME\|REPLACE_WITH" "$ENV_FILE"; then
  echo "FAIL: Placeholder secret found in $ENV_FILE"
  exit 1
fi

if grep -q "^ALLOW_PRODUCTION_MUTATIONS=true" "$ENV_FILE"; then
  echo "FAIL: ALLOW_PRODUCTION_MUTATIONS must be false"
  exit 1
fi

if grep -q "^ALLOW_SELF_APPROVAL=true" "$ENV_FILE"; then
  echo "FAIL: ALLOW_SELF_APPROVAL must be false"
  exit 1
fi

echo "Production config check PASSED for $ENV_FILE"
