# Adaptive Multi-Round Reasoning & Runtime Optimization

## Overview

Phase 12.1 closes the gap between standalone optimization utilities and the production LangGraph investigation workflow while recovering RCA Top-1 Accuracy from the Phase 12 regression (`0.8000` -> `1.0000`).

## Architecture

1. **Production LangGraph Integration (`backend/app/agent/graph.py`)**:
   - `supervisor_plan_node` loads the workspace `OptimizationPolicy` (`get_workspace_optimization_policy`), evaluates `assess_investigation_complexity`, records `optimization.policy_applied`, and tracks `plan_version`.
   - `validate_tasks_node` deduplicates redundant task requests (`deduplicate_task_requests`) when `task_deduplication_enabled=True` and builds a cycle-checked `TaskDAG` (`build_validated_task_dag`), emitting `optimization.dag_validated`.
2. **Adaptive Follow-Up & Sufficiency v2 (`backend/app/agent/optimization/adaptive_reasoning.py`)**:
   - `rank_followup_by_information_gain()` ranks uninvoked specialists using observed `error_rate` and `p95_latency_ms` when `has_root_cause_signal` is false or contradictions exist.
   - `assess_evidence_sufficiency_v2()` stops early only when `all_healthy_confirmed=True` or (`has_root_cause_signal=True` and `independent_groups_count >= 2`), eliminating premature early stops.
3. **UI Telemetry (`frontend/src/pages/InvestigationsPage.tsx`)**:
   - Displays `Adaptive Reasoning & Optimization Telemetry` card via `GET /api/v1/workspaces/{workspace_id}/investigations/{investigation_id}/optimization`.
