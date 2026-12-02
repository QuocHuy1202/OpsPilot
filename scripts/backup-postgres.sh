#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups/postgres}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-opspilot-postgres-1}"
POSTGRES_USER="${POSTGRES_USER:-opspilot}"
POSTGRES_DB="${POSTGRES_DB:-opspilot}"

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="$BACKUP_DIR/opspilot_${STAMP}.dump"

echo "Creating PostgreSQL custom-format backup: $OUT_FILE"
docker exec "$POSTGRES_CONTAINER" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "$OUT_FILE"
sha256sum "$OUT_FILE" > "${OUT_FILE}.sha256"

find "$BACKUP_DIR" -name "opspilot_*.dump*" -mtime +"$RETENTION_DAYS" -delete || true
echo "Backup completed and checksummed: ${OUT_FILE}.sha256"
