# Root Cause Analysis (Phase 5)

## Overview
`root_cause_agent` is the eighth registered agent in OpsPilot's LangGraph Supervisor–Worker workflow. It synthesizes specialist findings and persisted `EvidenceRecord`s into competing hypotheses, evidence quality assessments, heuristic rankings, UTC timelines, validated causal graphs, and immutable `RootCauseReport` snapshots.

## Workflow Integration
1. `Supervisor` plans and dispatches bounded specialist tasks (`metrics_agent`, `log_agent`, `database_agent`, `code_agent`, `service_agent`).
2. `Critic` verifies factual evidence provenance (`critic_review`).
3. `Supervisor` routes to `root_cause_analysis` (`root_cause_agent`).
4. `root_cause_agent` generates/revises competing hypotheses, scores them, builds the causal graph and timeline, and emits `FollowUpInvestigationRequest`s if critical evidence is missing.
5. `Critic` performs RCA validation (`rca_critic_review`) combining deterministic structural checks with optional LLM review.
6. If additional evidence is needed within budget, `Supervisor` dispatches bounded follow-up specialist tasks and re-runs RCA synthesis.
7. `finalize_investigation` assembles an immutable `RootCauseReport` with a Phase 6 `RemediationHandoff` contract (no executable remediation commands).

## Security & Ground-Truth Isolation
- `root_cause_agent` has `allowed_tools=()` and cannot mutate sandbox or production resources.
- Untrusted telemetry strings are sanitized against prompt injection (`sanitize_context_payload`).
- Evaluator-only fields (`scenario_id`, `expected_root_cause`, `ground_truth`) are stripped and rejected in follow-up validation.
