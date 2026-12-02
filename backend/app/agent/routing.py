"""Conditional routing functions for LangGraph Multi-Agent orchestration."""

from typing import Any

from langgraph.types import Send

from app.agent.state import InvestigationState


def route_after_validate_tasks(state: InvestigationState) -> list[Send] | str:
    """Fan-out pending tasks in bounded parallel batches, or proceed to assessment."""
    if state.get("cancellation_requested"):
        return "finalize_investigation"

    pending = list(state.get("pending_tasks") or [])
    if not pending:
        return "supervisor_assess"

    sends: list[Send] = []
    for task in pending:
        sends.append(
            Send(
                "run_specialist",
                {
                    "task": task,
                    "investigation_id": state.get("investigation_id", ""),
                    "incident_context": state.get("incident_context") or {},
                    "observation_time_range": state.get("observation_time_range") or {},
                    "evidence_records": state.get("evidence_records") or [],
                    "unresolved_questions": state.get("unresolved_questions") or [],
                    "caller_user_id": state.get("caller_user_id", ""),
                    "caller_role": state.get("caller_role", "investigator"),
                    "workspace_id": state.get("workspace_id", ""),
                    "project_id": state.get("project_id", ""),
                    "service_id": state.get("service_id", ""),
                    "incident_id": state.get("incident_id", ""),
                    "agent_run_id": state.get("agent_run_id", ""),
                    "request_id": state.get("request_id", ""),
                    "trace_id": state.get("trace_id", ""),
                    "execution_mode": state.get("execution_mode", "deterministic_test"),
                },
            )
        )
    return sends


def route_after_supervisor_assess(state: InvestigationState) -> str:
    """Route based on validated SupervisorDecision."""
    if state.get("cancellation_requested"):
        return "finalize_investigation"

    decision_dict: dict[str, Any] = state.get("last_supervisor_decision") or {}
    decision = str(decision_dict.get("decision", "FINALIZE_INCONCLUSIVE"))

    if decision in ("DISPATCH_TASKS", "REPLAN", "REQUEST_ADDITIONAL_EVIDENCE"):
        return "supervisor_plan"
    if decision == "REQUEST_CRITIC_REVIEW":
        return "critic_review"
    if decision == "RUN_ROOT_CAUSE_ANALYSIS":
        return "root_cause_analysis"
    if decision == "REQUEST_RCA_CRITIC_REVIEW":
        return "rca_critic_review"
    return "finalize_investigation"
