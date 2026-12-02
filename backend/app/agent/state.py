"""Typed LangGraph InvestigationState with concurrency-safe parallel reducers."""

from operator import add
from typing import Annotated, Any, TypedDict


def merge_unique_dicts(
    existing: list[dict[str, Any]] | None,
    incoming: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Append dict items while deduplicating by task_id or evidence_id when present."""
    result = list(existing or [])
    seen_keys: set[str] = set()
    for item in result:
        key = item.get("evidence_id") or item.get("task_id")
        if key:
            seen_keys.add(str(key))

    for item in incoming or []:
        key = item.get("evidence_id") or item.get("task_id")
        if key:
            s_key = str(key)
            if s_key in seen_keys:
                continue
            seen_keys.add(s_key)
        result.append(item)
    return result


def merge_unique_strings(
    existing: list[str] | None,
    incoming: list[str] | None,
) -> list[str]:
    """Merge string lists preserving order and removing exact duplicates."""
    result = list(existing or [])
    seen = set(result)
    for item in incoming or []:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def merge_token_usage(
    existing: dict[str, int] | None,
    incoming: dict[str, int] | None,
) -> dict[str, int]:
    """Sum token counters across parallel worker steps."""
    base = dict(existing or {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0})
    for k, v in (incoming or {}).items():
        base[k] = base.get(k, 0) + int(v)
    return base


class InvestigationState(TypedDict, total=False):
    """Shared LangGraph state for Hierarchical Multi-Agent investigation."""

    # Trusted backend identity & scope (never mutated by agents)
    investigation_id: str
    incident_id: str
    workspace_id: str
    project_id: str
    service_id: str
    agent_run_id: str
    caller_user_id: str
    caller_role: str
    request_id: str
    trace_id: str

    # Incident context & objective
    investigation_objective: str
    incident_context: dict[str, Any]
    observation_time_range: dict[str, Any]

    # Lifecycle & planning
    investigation_status: str
    investigation_plan: list[str]
    plan_version: int
    last_supervisor_decision: dict[str, Any]

    # Task queues & tracking
    pending_tasks: list[dict[str, Any]]
    active_tasks: list[dict[str, Any]]
    completed_tasks: Annotated[list[dict[str, Any]], merge_unique_dicts]
    failed_tasks: Annotated[list[dict[str, Any]], merge_unique_dicts]
    dispatched_fingerprints: Annotated[list[str], merge_unique_strings]

    # Findings & evidence (parallel-safe reducers)
    agent_findings: Annotated[list[dict[str, Any]], merge_unique_dicts]
    evidence_records: Annotated[list[dict[str, Any]], merge_unique_dicts]
    candidate_explanations: Annotated[list[str], merge_unique_strings]
    contradictions: Annotated[list[str], merge_unique_strings]
    unresolved_questions: list[str]
    critic_findings: dict[str, Any]
    investigation_summary: str

    # Budgets & termination
    iteration_count: int
    tool_call_count: Annotated[int, add]
    llm_call_count: Annotated[int, add]
    token_usage: Annotated[dict[str, int], merge_token_usage]
    estimated_cost: Annotated[float, add]
    execution_deadline: str
    remaining_budget: dict[str, Any]
    cancellation_requested: bool

    # Diagnostics
    errors: Annotated[list[str], merge_unique_strings]
    warnings: Annotated[list[str], merge_unique_strings]
    execution_mode: str

    # Root Cause Analysis (Phase 5)
    hypotheses: list[dict[str, Any]]
    hypothesis_revisions: list[dict[str, Any]]
    hypothesis_evidence: list[dict[str, Any]]
    evidence_quality_assessments: list[dict[str, Any]]
    hypothesis_scores: list[dict[str, Any]]
    causal_graph: dict[str, Any]
    incident_timeline: list[dict[str, Any]]
    selected_root_causes: list[dict[str, Any]]
    contributing_factors: list[str]
    triggering_events: list[str]
    unresolved_contradictions: list[dict[str, Any]]
    confidence_assessment: dict[str, Any]
    rca_status: str
    rca_iteration_count: int
    rca_review_result: dict[str, Any]
    rca_report: dict[str, Any]
    rca_follow_up_requests: list[dict[str, Any]]

    # Remediation & Approval (Phase 6)
    remediation_eligibility: dict[str, Any]
    remediation_candidates: list[dict[str, Any]]
    selected_candidate: dict[str, Any]
    risk_assessment: dict[str, Any]
    execution_plan_id: str
    execution_plan_version: int
    approval_request_id: str
    approval_status: str
    execution_id: str
    execution_status: str
    completed_execution_steps: list[dict[str, Any]]
    failed_execution_steps: list[dict[str, Any]]
    rollback_status: str
    post_execution_checks: dict[str, Any]
    remediation_report: dict[str, Any]
    verification_handoff: dict[str, Any]

    # Verification & Memory (Phase 7)
    historical_memories: list[dict[str, Any]]
    verification_report: dict[str, Any]
