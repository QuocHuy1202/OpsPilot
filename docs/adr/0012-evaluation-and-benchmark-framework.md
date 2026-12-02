# ADR-0012: Multi-Agent Evaluation & Benchmark Framework

## Status
Accepted (Phase 9)

## Context
OpsPilot Phases 1–8 established a 10-agent LangGraph system, 20 read-only tools, RCA, human-approved remediation, verification, operational memory, and visualization dashboards. Phase 9 requires a reproducible evaluation framework that measures both Single-Agent vs Multi-Agent configurations (`E01`–`E06`) and enforces strict ground-truth isolation, cost controls, and security gates.

## Decision
1. **Isolated `evaluation/` Package**: Placed evaluation datasets, ground truth, replay adapters, Single-Agent baseline, scoring engine, statistical comparisons, and report generation in `evaluation/`, separate from `backend/app/`.
2. **Ground-Truth Isolation**: `EvaluationCase` exposes only symptom descriptions to agents; `EvaluationGroundTruth` is stored separately and verified via `check_ground_truth_leakage()`. Evaluation REST APIs (`/api/v1/workspaces/{id}/evaluations/*`) are restricted to `approver`/`admin` roles and never expose raw ground truth.
3. **Explicit Execution Modes & Paid Guardrails**: Stratified `DETERMINISTIC_TEST`, `TELEMETRY_REPLAY`, `SYNTHETIC_FIXTURE`, and `REAL_LLM`. `REAL_LLM` fails closed (`BLOCKED`) unless `LLM_API_KEY` is configured and explicit paid-budget authorization (`confirm_paid_execution=True` and `max_estimated_cost_usd > 0`) is provided.

## Consequences
- Deterministic workflow correctness is verified cleanly in CI at zero external LLM cost.
- Real LLM intelligence and real semantic embedding quality remain honestly labeled `BLOCKED` until credentials are authorized.
