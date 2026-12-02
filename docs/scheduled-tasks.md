# Durable Scheduled Tasks

- **Tables**: `scheduled_jobs`, `scheduled_job_runs`.
- **Distributed Locking & Idempotency**: `execute_scheduled_job()` acquires `lock_owner` + `locked_until` and computes `idempotency_key = "{job_id}:{interval_bucket}"`, guaranteeing no duplicate execution across worker restarts or concurrent triggers.
- **Worker Integration**: `backend/app/workers/investigation_worker.py` polls `run_due_scheduled_jobs()` every 30 seconds for deterministic health/report jobs without consuming Antigravity quota.
