# OpsPilot Multi-Agent Optimization (Phase 12)

## Architecture (`backend/app/agent/optimization/`)
- `contracts.py`: `OptimizationPolicy`, `InvestigationComplexityAssessment`, `RoutingDecision`, `TaskDAGSummary`, `EvidenceSufficiencyAssessment`, `AgentContributionRecord`, `OptimizationTelemetry`, `ReasoningProvenance`.
- `complexity.py`: Classifies `SIMPLE`, `MODERATE`, `COMPLEX`, `CRITICAL`, `UNKNOWN` from observable signals only.
- `routing.py`: Adaptive specialist selection with rationale, priority, and dependencies.
- `task_dag.py`: Cycle detection, topological order, and critical path calculation.
- `deduplication.py`: Deterministic SHA-256 task fingerprinting.
- `evidence_cache.py`: Bounded read-only `ToolResultCache` (never caches auth errors or mutations; always bypassed during recovery verification).
- `context_compression.py`: Repeated log grouping and duplicate observation removal while preserving contradictions and outliers.
- `stopping.py`: Evidence sufficiency assessment (never early-stops on contradictions or skips RCA/Critic/Approval).
- `contribution.py`: Per-agent unique vs duplicate evidence and accepted/rejected findings.
