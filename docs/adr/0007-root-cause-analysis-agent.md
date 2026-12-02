# ADR-0007: Root Cause Analysis Agent & Evidence-Grounded Synthesis

## Status
Accepted (Phase 5)

## Context
Phase 4 established the 7-agent Hierarchical Multi-Agent workflow (`supervisor`, five specialists, and `critic_agent`) using LangGraph. While specialists collect real telemetry and the Critic verifies evidence references, OpsPilot requires a dedicated synthesis layer to transform collected evidence into competing hypotheses, causal graphs, normalized timelines, confidence assessments, and immutable RCA reports.

## Decision
Register an eighth agent, `root_cause_agent`, implementing `RootCauseAgentInterface` inside the existing LangGraph Supervisor–Worker topology:
1. `root_cause_agent` operates strictly as a read-only synthesis agent (`allowed_tools=()`).
2. Additional evidence collection must be submitted via typed `FollowUpInvestigationRequest` objects to the Supervisor, never by bypassing Supervisor or invoking specialists directly.
3. Hypothesis scoring uses versioned engineering heuristics (`rca-heuristic-v1`) that deduplicate correlated evidence by `independence_group` and explicitly disclaim that scores are **not** calibrated probabilities.
4. Qualitative confidence (`HIGH`, `MEDIUM`, `LOW`, `INSUFFICIENT_EVIDENCE`) is governed by deterministic evidence rules rather than score alone.
5. `critic_agent` is extended to validate RCA results deterministically before optional LLM review.

## Consequences
- Preserves centralized budget enforcement, RBAC, workspace isolation, and ground-truth isolation.
- Supports `INCONCLUSIVE` outcomes when evidence is missing, healthy, or contradictory.
- Prepares a typed `RemediationHandoff` contract for Phase 6 without executing any mutations.
