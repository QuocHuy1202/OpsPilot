# OpsPilot Dashboard Metrics & Attribution

## Overview Metrics (`GET /dashboard/overview`)
- `open_incidents` / `total_incidents`
- `active_investigations` / `completed_investigations`
- `pending_approvals`
- `agent_remediated_recoveries`: Only counts `VERIFIED_RECOVERED` runs where `recovery_attribution == "AGENT_REMEDIATED"`.
- `human_remediated_recoveries`: Counts `VERIFIED_RECOVERED` runs where `recovery_attribution == "HUMAN_REMEDIATED"`.
- `external_or_cleanup_recoveries`: Counts `EXTERNAL_RECOVERY` and `EVALUATOR_CLEANUP` outcomes separately so they never inflate agent remediation metrics.
- `blocked_remediations`: Counts `RemediationPlanRecord` entries with `eligibility_json.status == "BLOCKED"`.

## Usage & Cost (`GET /dashboard/usage`)
Separates `deterministic_test` runs from `litellm` runs and reports `cost_tracking_status` (`UNAVAILABLE_NO_LLM_KEY`, `DETERMINISTIC_TEST_ONLY`, or `TRACKED_LITELLM`).
