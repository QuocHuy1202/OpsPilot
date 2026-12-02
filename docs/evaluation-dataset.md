# Evaluation Dataset & Ground-Truth Isolation (Phase 2)

## 1. Location & Schema

The evaluator-only ground-truth dataset is stored at `fixtures/evaluation/incident_scenarios.json`.
Each scenario record defines:
- `scenario_id`, `incident_category`, `affected_service`
- `ground_truth_root_cause`
- `expected_evidence_categories`
- `acceptable_investigation_paths` (supports multiple valid tool sequences)
- `acceptable_remediation_actions`
- `reset_validation_criteria`

## 2. Isolation Guarantees

Ground-truth records are **never** exposed to:
- `orders-api-sandbox` or `inventory-service-sandbox`
- `sandbox-executor` `/scenarios` catalog
- Application logs or OpenTelemetry spans
- Prometheus metric labels
- Investigation-facing APIs (`/api/v1/workspaces/{id}/sandbox/*` or `/incidents`)

Future Phase 3+ evaluation runners read `fixtures/evaluation/incident_scenarios.json` strictly out-of-band after an investigation run completes.
