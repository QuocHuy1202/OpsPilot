# ADR-0016: Adaptive Multi-Round Reasoning, Accuracy Recovery, and Runtime Optimization Wiring

- Status: Accepted
- Date: 2026-12-02
- Authors: OpsPilot Engineering

## Context

Phase 12 (`OPT-02..OPT-07`) reduced specialist invocations (`204 -> 83`) and tool calls (`374 -> 42`) on the `validation` split (`34` cases), but introduced a severe RCA Top-1 Accuracy regression (`1.0000 -> 0.8000` in Phase 12 benchmark; `0.8333` after routing keyword cleanup). Case-level analysis showed three root causes:
1. False-positive keyword matching in `routing.py` (`"order"` matched `database_agent`, crowding out `service_agent` on `dependency_failure` cases under a 3-specialist budget).
2. Single-pass specialist routing with count-only early stopping (`independent_groups_count >= 3`) lacked hypothesis-driven follow-up when initial specialists saw symptoms without a decisive root-cause signal.
3. Cross-case cache key collision in `evaluation/optimization_benchmark.py` (using only `service_name` without `investigation_id`) caused stale telemetry from earlier cases to contaminate later cases.

## Decision

1. **Production Graph Wiring**: Wire `get_workspace_optimization_policy`, `assess_investigation_complexity`, `deduplicate_task_requests`, and `build_validated_task_dag` directly into `supervisor_plan_node` and `validate_tasks_node` in `backend/app/agent/graph.py`, emitting `optimization.policy_applied` and `optimization.dag_validated` events.
2. **Adaptive Multi-Round Reasoning**: Add `app/agent/optimization/adaptive_reasoning.py` with `HypothesisGap`, `PlanRevisionRecord`, `rank_followup_by_information_gain()`, and `assess_evidence_sufficiency_v2()` (requires `has_root_cause_signal and independent_groups_count >= 2`, or `all_healthy_confirmed`, preventing premature stopping when root cause is unconfirmed).
3. **Cache Isolation**: Scope `ToolResultCache` keys in benchmark and runtime callers by `investigation_id` / case scope so stale telemetry never leaks across investigations.
4. **Telemetry Visibility**: Surface investigation optimization telemetry (`complexity`, `sufficiency`, `task_dag`, `skipped_agents`, `reasoning_provenance`) in `InvestigationsPage.tsx`.

## Consequences

- `OPT-11` recovers `RCA Top-1 Accuracy` to `1.0000` on both `validation` (`34` cases) and held-out `test` (`26` cases) splits while preserving `59.3%` specialist reduction, `56.1%` tool call reduction, and `54.7%` median context reduction on `validation`.
- Deterministic safety controls (`safety_controls_locked=True`), read-only tool boundaries, and human-approved remediation remain unchanged.
