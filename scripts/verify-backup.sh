#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 1 ]; then
  echo "Usage: $0 <backup.dump>"
  exit 2
fi

DUMP_FILE="$1"
VERIFY_DB="opspilot_verify_$(date -u +%s)"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-opspilot-postgres-1}"
POSTGRES_USER="${POSTGRES_USER:-opspilot}"

./scripts/restore-postgres.sh "$DUMP_FILE" "$VERIFY_DB"
docker exec "$POSTGRES_CONTAINER" psql -U "$POSTGRES_USER" -d "$VERIFY_DB" -c "SELECT count(*) AS incidents FROM incidents; SELECT count(*) AS investigations FROM investigations;"
docker exec "$POSTGRES_CONTAINER" psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS \"$VERIFY_DB\";"
echo "Backup verification PASSED for $DUMP_FILE"
