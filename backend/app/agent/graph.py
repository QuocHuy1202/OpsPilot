"""LangGraph Hierarchical Multi-Agent investigation workflow."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.budget import BudgetManager
from app.agent.context_builder import build_specialist_context
from app.agent.contracts import SpecialistAgentId
from app.agent.evidence import validate_evidence_references
from app.agent.llm import LLMGateway
from app.agent.registry import get_agent_registry
from app.agent.routing import route_after_supervisor_assess, route_after_validate_tasks
from app.agent.state import InvestigationState
from app.agent.supervisor import run_supervisor_step
from app.agent.task_manager import create_delegated_tasks
from app.agent.workers.code_agent import run_code_agent
from app.agent.workers.critic_agent import run_critic_agent
from app.agent.workers.database_agent import run_database_agent
from app.agent.workers.log_agent import run_log_agent
from app.agent.workers.metrics_agent import run_metrics_agent
from app.agent.workers.service_agent import run_service_agent
from app.tools.contracts import ExecutionContext

EventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]


@dataclass
class GraphRuntimeContext:
    """Non-serializable runtime dependencies keyed by investigation_id."""

    budget: BudgetManager
    session_factory: async_sessionmaker[AsyncSession]
    emit_event: EventCallback
    is_cancelling: Callable[[], Awaitable[bool]]
    gateway: LLMGateway | None = None


_RUNTIME_CONTEXTS: dict[str, GraphRuntimeContext] = {}


def register_runtime_context(investigation_id: str, ctx: GraphRuntimeContext) -> None:
    """Register runtime dependencies for an active investigation run."""
    _RUNTIME_CONTEXTS[investigation_id] = ctx


def unregister_runtime_context(investigation_id: str) -> None:
    """Clean up runtime dependencies after run completion."""
    _RUNTIME_CONTEXTS.pop(investigation_id, None)


def _get_runtime(state: Mapping[str, Any]) -> GraphRuntimeContext:
    inv_id = str(state.get("investigation_id", ""))
    if inv_id not in _RUNTIME_CONTEXTS:
        raise RuntimeError(f"Missing GraphRuntimeContext for investigation {inv_id}")
    return _RUNTIME_CONTEXTS[inv_id]


SPECIALIST_DISPATCH = {
    "metrics_agent": run_metrics_agent,
    "log_agent": run_log_agent,
    "database_agent": run_database_agent,
    "code_agent": run_code_agent,
    "service_agent": run_service_agent,
}


async def load_context_node(state: InvestigationState) -> dict[str, Any]:
    """Check cancellation and emit investigation.started."""
    rt = _get_runtime(state)
    await rt.emit_event(
        "investigation.started", {"objective": state.get("investigation_objective", "")}
    )
    cancelled = await rt.is_cancelling()
    return {
        "investigation_status": "CANCELLING" if cancelled else "RUNNING",
        "cancellation_requested": cancelled,
    }


async def initialize_state_node(state: InvestigationState) -> dict[str, Any]:
    """Initialize budget snapshot and default counters."""
    rt = _get_runtime(state)
    return {
        "iteration_count": state.get("iteration_count") or 0,
        "plan_version": state.get("plan_version") or 0,
        "execution_deadline": rt.budget.deadline.isoformat(),
        "remaining_budget": rt.budget.snapshot(),
    }


async def supervisor_plan_node(state: InvestigationState) -> dict[str, Any]:
    """Run Supervisor planning turn to select specialists and tasks."""
    rt = _get_runtime(state)
    if await rt.is_cancelling():
        return {"cancellation_requested": True}

    mode = str(state.get("execution_mode", "deterministic_test"))
    decision, usage = await run_supervisor_step(
        state=state,
        budget=rt.budget,
        mode=mode,
        gateway=rt.gateway,
    )
    plan_version = int(state.get("plan_version") or 0) + 1
    iteration = int(state.get("iteration_count") or 0) + 1
    ev_type = "supervisor.plan.created" if plan_version == 1 else "supervisor.plan.updated"
    await rt.emit_event(
        ev_type,
        {
            "plan_version": plan_version,
            "decision": decision.decision,
            "rationale": decision.rationale,
            "plan_steps": decision.plan_steps,
        },
    )
    return {
        "last_supervisor_decision": decision.model_dump(mode="json"),
        "investigation_plan": decision.plan_steps or state.get("investigation_plan") or [],
        "plan_version": plan_version,
        "iteration_count": iteration,
        "llm_call_count": int(usage.get("llm_calls", 0)),
        "token_usage": {
            "input_tokens": int(usage.get("input_tokens", 0)),
            "output_tokens": int(usage.get("output_tokens", 0)),
            "total_tokens": int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0)),
        },
        "estimated_cost": float(usage.get("cost_usd", 0.0)),
        "remaining_budget": rt.budget.snapshot(),
    }


async def validate_tasks_node(state: InvestigationState) -> dict[str, Any]:
    """Validate, deduplicate, and bound Supervisor-allocated specialist tasks."""
    rt = _get_runtime(state)
    decision_dict = state.get("last_supervisor_decision") or {}
    raw_tasks = decision_dict.get("tasks") or []
    if not raw_tasks or decision_dict.get("decision") in (
        "STOP_CANCELLED",
        "STOP_BUDGET_EXCEEDED",
        "FINALIZE_INVESTIGATION",
        "FINALIZE_INCONCLUSIVE",
        "REQUEST_CRITIC_REVIEW",
    ):
        return {"pending_tasks": []}

    from app.agent.contracts import TaskAllocation

    allocations = [TaskAllocation.model_validate(t) for t in raw_tasks]
    created, warnings = create_delegated_tasks(
        allocations=allocations,
        existing_fingerprints=list(state.get("dispatched_fingerprints") or []),
        registry=get_agent_registry(),
        deadline_utc=rt.budget.deadline,
        max_tasks=rt.budget.max_tasks,
        already_delegated=rt.budget.delegated_tasks,
    )
    # Cap batch size to max_parallel_workers
    batch = created[: rt.budget.max_parallel_workers]
    for task in batch:
        await rt.emit_event(
            "agent.task.assigned",
            {
                "task_id": task["task_id"],
                "agent_id": task["assigned_agent_id"],
                "objective": task["objective"],
            },
        )

    return {
        "pending_tasks": batch,
        "active_tasks": batch,
        "dispatched_fingerprints": [t["fingerprint"] for t in batch],
        "warnings": warnings,
    }


async def run_specialist_node(payload: dict[str, Any]) -> dict[str, Any]:
    """Execute one specialist task (invoked in parallel via Send)."""
    rt = _get_runtime(payload)
    task = payload["task"]
    agent_id: SpecialistAgentId = task["assigned_agent_id"]
    runner_fn = SPECIALIST_DISPATCH[agent_id]

    await rt.emit_event(
        "agent.task.started",
        {"task_id": task["task_id"], "agent_id": agent_id},
    )

    specialist_ctx = build_specialist_context(payload, task=task)  # type: ignore[arg-type]
    exec_ctx = ExecutionContext(
        user_id=UUID(payload["caller_user_id"]),
        workspace_id=UUID(payload["workspace_id"]),
        role=str(payload["caller_role"]),
        project_id=UUID(payload["project_id"]) if payload.get("project_id") else None,
        service_id=UUID(payload["service_id"]) if payload.get("service_id") else None,
        incident_id=UUID(payload["incident_id"]) if payload.get("incident_id") else None,
        agent_run_id=UUID(payload["agent_run_id"]) if payload.get("agent_run_id") else None,
        request_id=str(payload["request_id"]),
        trace_id=str(payload.get("trace_id", "")),
        execution_source="agent",
        deadline_utc=rt.budget.deadline,
    )

    async with rt.session_factory() as session:
        output, evidence = await runner_fn(
            task=task,
            specialist_context=specialist_ctx,
            base_exec_context=exec_ctx,
            budget=rt.budget,
            session=session,
            mode=str(payload.get("execution_mode", "deterministic_test")),
            gateway=rt.gateway,
        )
        await session.commit()

    task_record = dict(task)
    task_record["status"] = output.status
    ev_event = (
        "agent.task.completed" if output.status in ("COMPLETED", "PARTIAL") else "agent.task.failed"
    )
    await rt.emit_event(
        ev_event,
        {
            "task_id": task["task_id"],
            "agent_id": agent_id,
            "status": output.status,
            "tool_calls_used": output.tool_calls_used,
            "evidence_count": len(evidence),
        },
    )

    is_failed = output.status in ("FAILED", "CANCELLED", "BUDGET_EXCEEDED")
    return {
        "completed_tasks": [] if is_failed else [task_record],
        "failed_tasks": [task_record] if is_failed else [],
        "agent_findings": [output.model_dump(mode="json")],
        "evidence_records": evidence,
        "candidate_explanations": output.candidate_explanations,
        "contradictions": output.contradictions,
        "tool_call_count": output.tool_calls_used,
        "llm_call_count": output.llm_calls_used,
        "token_usage": {
            "input_tokens": output.tokens_used,
            "output_tokens": 0,
            "total_tokens": output.tokens_used,
        },
        "estimated_cost": output.estimated_cost_usd,
        "warnings": output.warnings,
    }


async def merge_findings_node(state: InvestigationState) -> dict[str, Any]:
    """Clear active/pending queues after fan-in merge and refresh budget snapshot."""
    rt = _get_runtime(state)
    return {
        "pending_tasks": [],
        "active_tasks": [],
        "remaining_budget": rt.budget.snapshot(),
    }


async def validate_evidence_node(state: InvestigationState) -> dict[str, Any]:
    """Deterministically validate evidence references across all worker findings."""
    supported, unsupported = validate_evidence_references(
        findings=list(state.get("agent_findings") or []),
        evidence_records=list(state.get("evidence_records") or []),
    )
    warnings: list[str] = []
    if unsupported:
        warnings.append(f"Detected {len(unsupported)} claims lacking valid evidence_refs")
    return {
        "warnings": warnings,
        "unresolved_questions": (
            ["Verify unsupported claims with additional evidence"] if unsupported else []
        ),
    }


async def supervisor_assess_node(state: InvestigationState) -> dict[str, Any]:
    """Run Supervisor assessment to decide Critic review, replanning, or finalization."""
    rt = _get_runtime(state)
    if await rt.is_cancelling():
        return {"cancellation_requested": True}

    mode = str(state.get("execution_mode", "deterministic_test"))
    decision, usage = await run_supervisor_step(
        state=state,
        budget=rt.budget,
        mode=mode,
        gateway=rt.gateway,
    )
    return {
        "last_supervisor_decision": decision.model_dump(mode="json"),
        "llm_call_count": int(usage.get("llm_calls", 0)),
        "token_usage": {
            "input_tokens": int(usage.get("input_tokens", 0)),
            "output_tokens": int(usage.get("output_tokens", 0)),
            "total_tokens": int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0)),
        },
        "estimated_cost": float(usage.get("cost_usd", 0.0)),
        "remaining_budget": rt.budget.snapshot(),
    }


async def critic_review_node(state: InvestigationState) -> dict[str, Any]:
    """Execute Critic Agent to review evidence quality and completeness."""
    rt = _get_runtime(state)
    if await rt.is_cancelling():
        return {"cancellation_requested": True}

    critic = await run_critic_agent(
        findings=list(state.get("agent_findings") or []),
        evidence_records=list(state.get("evidence_records") or []),
        budget=rt.budget,
        mode=str(state.get("execution_mode", "deterministic_test")),
        gateway=rt.gateway,
    )
    await rt.emit_event(
        "critic.review.completed",
        {"verdict": critic.verdict, "rationale": critic.rationale},
    )
    return {
        "critic_findings": critic.model_dump(mode="json"),
        "contradictions": critic.contradictions,
        "unresolved_questions": critic.missing_evidence,
        "remaining_budget": rt.budget.snapshot(),
    }


async def finalize_investigation_node(state: InvestigationState) -> dict[str, Any]:
    """Compute final investigation status and concise evidence-backed summary."""
    rt = _get_runtime(state)
    decision_dict = state.get("last_supervisor_decision") or {}
    decision_type = str(decision_dict.get("decision", ""))

    if state.get("cancellation_requested") or decision_type == "STOP_CANCELLED":
        status = "CANCELLED"
        summary = "Investigation cancelled; partial evidence preserved."
    elif decision_type == "STOP_BUDGET_EXCEEDED" or rt.budget.is_exhausted():
        status = "BUDGET_EXCEEDED"
        summary = decision_dict.get("summary") or "Budget exhausted; partial evidence preserved."
    elif decision_type == "FINALIZE_INCONCLUSIVE" or not state.get("evidence_records"):
        status = "INCONCLUSIVE"
        summary = decision_dict.get("summary") or "Insufficient evidence to conclude."
    else:
        status = "COMPLETED"
        summary = decision_dict.get("summary") or "Investigation completed with collected evidence."

    return {
        "investigation_status": status,
        "investigation_summary": summary,
        "remaining_budget": rt.budget.snapshot(),
    }


async def persist_results_node(state: InvestigationState) -> dict[str, Any]:
    """Emit terminal investigation event."""
    rt = _get_runtime(state)
    status = str(state.get("investigation_status", "COMPLETED"))
    ev_name = {
        "COMPLETED": "investigation.completed",
        "INCONCLUSIVE": "investigation.inconclusive",
        "CANCELLED": "investigation.cancelled",
        "BUDGET_EXCEEDED": "budget.exceeded",
    }.get(status, "investigation.failed")
    await rt.emit_event(
        ev_name,
        {
            "status": status,
            "evidence_count": len(state.get("evidence_records") or []),
            "summary": state.get("investigation_summary", ""),
        },
    )
    return {}


def build_investigation_graph(*, checkpointer: Any = None) -> Any:
    """Compile the LangGraph Hierarchical Multi-Agent workflow."""
    builder = StateGraph(InvestigationState)

    builder.add_node("load_context", load_context_node)
    builder.add_node("initialize_state", initialize_state_node)
    builder.add_node("supervisor_plan", supervisor_plan_node)
    builder.add_node("validate_tasks", validate_tasks_node)
    builder.add_node("run_specialist", run_specialist_node)  # type: ignore[arg-type]
    builder.add_node("merge_findings", merge_findings_node)
    builder.add_node("validate_evidence", validate_evidence_node)
    builder.add_node("supervisor_assess", supervisor_assess_node)
    builder.add_node("critic_review", critic_review_node)
    builder.add_node("finalize_investigation", finalize_investigation_node)
    builder.add_node("persist_results", persist_results_node)

    builder.add_edge(START, "load_context")
    builder.add_edge("load_context", "initialize_state")
    builder.add_edge("initialize_state", "supervisor_plan")
    builder.add_edge("supervisor_plan", "validate_tasks")
    builder.add_conditional_edges("validate_tasks", route_after_validate_tasks)
    builder.add_edge("run_specialist", "merge_findings")
    builder.add_edge("merge_findings", "validate_evidence")
    builder.add_edge("validate_evidence", "supervisor_assess")
    builder.add_conditional_edges(
        "supervisor_assess",
        route_after_supervisor_assess,
        {
            "supervisor_plan": "supervisor_plan",
            "critic_review": "critic_review",
            "finalize_investigation": "finalize_investigation",
        },
    )
    builder.add_edge("critic_review", "supervisor_assess")
    builder.add_edge("finalize_investigation", "persist_results")
    builder.add_edge("persist_results", END)

    return builder.compile(checkpointer=checkpointer)
