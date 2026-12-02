# Verification Architecture (Phase 7)

- **Tenth Agent:** `verification_agent` (`backend/app/agent/workers/verification_agent.py`)
- **Criteria Engine:** Evaluates `SERVICE_HEALTH`, `SERVICE_READINESS`, `ERROR_RATE`, `LATENCY_P95`, `DATABASE_INDEX_STATE`, `CONNECTION_POOL_AVAILABILITY`, `DEPENDENCY_HEALTH`, and `CPU_UTILIZATION`.
- **Workload Comparability:** Rejects recovery claims when post-remediation sample count is below `min_samples` or load ratio `< 0.4` of reference traffic.
- **Recovery Classifications:** `VERIFIED_RECOVERED`, `PARTIALLY_RECOVERED`, `NOT_RECOVERED`, `REGRESSION_DETECTED`, `INSUFFICIENT_EVIDENCE`, `VERIFICATION_BLOCKED`.
- **Incident Closure:** `REQUIRE_HUMAN_INCIDENT_CLOSURE=true` requires human confirmation via `/incidents/{incident_id}/confirm-closure` after a `VERIFIED_RECOVERED` report.
