# Backup, Restore, and Disaster Recovery

## Backup & Verification Scripts
- `scripts/backup-postgres.sh`: Creates timestamped custom-format `pg_dump -Fc` + SHA-256 checksums (`RETENTION_DAYS=14`).
- `scripts/restore-postgres.sh <dump> [target_db]`: Verifies SHA-256 and restores into an isolated target DB.
- `scripts/verify-backup.sh <dump>`: Restores into a temporary `opspilot_verify_<ts>` DB, validates row counts, and drops the temporary DB.

## Local Verification Result
Verified on `opspilot-postgres-1`: `pg_dump -Fc` -> `pg_restore` into `opspilot_verify_restore` -> `SELECT count(*) FROM incidents` returned `66` -> temporary DB dropped cleanly.

## Disaster Recovery Objectives (Proposed Targets)
- **RPO**: 24 hours (daily automated backups)
- **RTO**: 2 hours (single-host rebuild + restore)
*Note*: Single-host deployment cannot survive host disk loss without off-host backup replication.
