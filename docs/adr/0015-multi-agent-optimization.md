# ADR-0015: Versioned Multi-Agent Optimization Policies

## Status
Accepted (Phase 12)

## Context
Phases 1–11.1 established the 10-agent LangGraph architecture and Antigravity Interactive MCP integration. Running all specialists unconditionally with uncompressed logs increases latency and subscription quota usage.

## Decision
1. **Versioned `OptimizationPolicy`**: Introduced `baseline`, `optimized`, and `experimental` policy modes in `backend/app/agent/optimization/` (`safety_controls_locked=True` enforced server-side).
2. **Observable Complexity & Adaptive Routing**: `assess_investigation_complexity` and `compute_adaptive_routing` select relevant specialists without reading evaluator labels or `INC` IDs.
3. **Task DAG, Deduplication, Bounded Cache & Compression**: Added cycle-checked `build_validated_task_dag`, SHA-256 `deduplicate_task_requests`, workspace-isolated `ToolResultCache` (bypassed for verification and invalidated on remediation), and `compress_context_package` (preserving outliers and contradictions).
4. **Honest Trade-Off Reporting**: Optimization policies are evaluated via `OPT-01`..`OPT-07` on the `validation` split (`evaluation/optimization_benchmark.py`) without tuning on held-out `test` cases.
