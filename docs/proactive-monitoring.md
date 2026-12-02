# Proactive Monitoring & Deterministic Anomaly Detection

- **Evaluation (`backend/app/monitoring/anomaly_detection.py`)**: Deterministic threshold comparison (`gt`, `gte`, `lt`, `lte`) with `min_samples` and `consecutive_violations_required`.
- **Missing Telemetry**: `telemetry_available=False` returns `TELEMETRY_UNAVAILABLE` (`anomalous=False`), never `Healthy` or `NORMAL`.
- **Alert Deduplication**: Alerts are fingerprinted by `(workspace_id, rule_id, service_name, metric_name)`. Ongoing anomalies update `last_observed_at` and `sample_count` on the existing `FIRING`/`ACKNOWLEDGED` alert rather than creating duplicate incidents.
- **Incident Preservation**: When samples return to `NORMAL`, the alert transitions to `RESOLVED`, while any linked `Incident` remains open for human closure (`REQUIRE_HUMAN_INCIDENT_CLOSURE=true`).
- **Auto-Investigation Policy**: Defaults to `NOTIFY_ONLY`. When `CREATE_INCIDENT_AND_QUEUE_INVESTIGATION` or `AUTO_INVESTIGATE_WHEN_RUNTIME_READY` is enabled in `antigravity_interactive` mode, pending tasks are created in `WAITING_FOR_USER` state.
