#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 1 ]; then
  echo "Usage: $0 <backup.dump> [target_db]"
  exit 2
fi

DUMP_FILE="$1"
TARGET_DB="${2:-opspilot_restore_test}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-opspilot-postgres-1}"
POSTGRES_USER="${POSTGRES_USER:-opspilot}"

if [ -f "${DUMP_FILE}.sha256" ]; then
  sha256sum -c "${DUMP_FILE}.sha256"
fi

echo "Restoring $DUMP_FILE into database '$TARGET_DB'..."
docker exec -i "$POSTGRES_CONTAINER" psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS \"$TARGET_DB\";"
docker exec -i "$POSTGRES_CONTAINER" psql -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE \"$TARGET_DB\";"
docker exec -i "$POSTGRES_CONTAINER" pg_restore -U "$POSTGRES_USER" -d "$TARGET_DB" --no-owner --no-privileges < "$DUMP_FILE"
echo "Restore into '$TARGET_DB' completed."
