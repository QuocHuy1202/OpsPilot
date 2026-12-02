"""LangGraph Hierarchical Multi-Agent investigation workflow."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.budget import BudgetManager
from app.agent.context_builder import build_specialist_context
from app.agent.contracts import SpecialistAgentId
from app.agent.evidence import validate_evidence_references
from app.agent.llm import LLMGateway
from app.agent.rca.contracts import (
    ConfidenceAssessment,
    FollowUpInvestigationRequest,
    RCACriticVerdict,
    RootCauseAnalysisRequest,
    RootCauseAnalysisResult,
)
from app.agent.rca.policies import validate_follow_up_request
from app.agent.rca.report import build_root_cause_report
from app.agent.registry import get_agent_registry
from app.agent.routing import route_after_supervisor_assess, route_after_validate_tasks
from app.agent.state import InvestigationState
from app.agent.supervisor import run_supervisor_step
from app.agent.task_manager import create_delegated_tasks
from app.agent.workers.code_agent import run_code_agent
from app.agent.workers.critic_agent import run_critic_agent, run_rca_critic_review
from app.agent.workers.database_agent import run_database_agent
from app.agent.workers.log_agent import run_log_agent
from app.agent.workers.metrics_agent import run_metrics_agent
from app.agent.workers.root_cause_agent import (
    parse_existing_hypotheses,
    parse_existing_revisions,
    run_root_cause_agent,
)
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
    """Check cancellation, retrieve bounded workspace historical memory, and emit started."""
    rt = _get_runtime(state)
    await rt.emit_event(
        "investigation.started", {"objective": state.get("investigation_objective", "")}
    )

    historical_memories: list[dict[str, Any]] = []
    from app.core.config import get_settings

    cfg = get_settings()
    if cfg.memory_enabled and state.get("workspace_id"):
        try:
            from sqlalchemy import select

            from app.db.models import MemoryRecordDB
            from app.memory.contracts import MemoryProvenance, MemoryRecord, MemoryRetrievalQuery
            from app.memory.retrieval import retrieve_memories

            ws_uuid = UUID(state["workspace_id"])
            async with rt.session_factory() as session:
                rows = (
                    (
                        await session.execute(
                            select(MemoryRecordDB)
                            .where(MemoryRecordDB.workspace_id == ws_uuid)
                            .order_by(MemoryRecordDB.created_at.desc())
                            .limit(50)
                        )
                    )
                    .scalars()
                    .all()
                )
            candidates = [
                MemoryRecord(
                    memory_id=r.memory_id,
                    workspace_id=str(r.workspace_id),
                    service_name=r.service_name,
                    memory_type=r.memory_type,
                    title=r.title,
                    summary=r.summary,
                    symptoms=list(r.symptoms_json),
                    root_cause_summary=r.root_cause_summary,
                    remediation_action_id=r.remediation_action_id,
                    outcome_label=r.outcome_label,
                    status=r.status,
                    content_version=r.content_version,
                    content_hash=r.content_hash,
                    provenance=MemoryProvenance.model_validate(r.provenance_json),
                    content_json=dict(r.content_json),
                )
                for r in rows
            ]
            q_text = f"{state.get('investigation_objective', '')} {(state.get('incident_context') or {}).get('description', '')}"
            if len(q_text.strip()) >= 2 and candidates:
                res = await retrieve_memories(
                    query=MemoryRetrievalQuery(
                        workspace_id=str(ws_uuid),
                        query_text=q_text[:400],
                        top_k=cfg.memory_retrieval_top_k,
                    ),
                    candidates=candidates,
                )
                historical_memories = [
                    {
                        "memory_id": it.memory.memory_id,
                        "memory_type": it.memory.memory_type,
                        "status": it.memory.status,
                        "outcome_label": it.memory.outcome_label,
                        "title": it.memory.title,
                        "summary": it.memory.summary[:400],
                        "fused_score": it.fused_score,
                        "advisory_only": True,
                    }
                    for it in res.items
                ]
                if historical_memories:
                    await rt.emit_event(
                        "memory.retrieved",
                        {
                            "retrieval_mode": res.retrieval_mode,
                            "count": len(historical_memories),
                            "memory_ids": [m["memory_id"] for m in historical_memories],
                        },
                    )
        except Exception:
            historical_memories = []

    cancelled = await rt.is_cancelling()
    return {
        "investigation_status": "CANCELLING" if cancelled else "RUNNING",
        "cancellation_requested": cancelled,
        "historical_memories": historical_memories,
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
    if plan_version == 1 and state.get("workspace_id"):
        from app.agent.optimization.complexity import assess_investigation_complexity
        from app.agent.optimization.routing import compute_adaptive_routing
        from app.api.v1.optimization import get_workspace_optimization_policy

        opt_policy = get_workspace_optimization_policy(UUID(state["workspace_id"]))
        inc_ctx = state.get("incident_context") or {}
        symptoms_text = f"{inc_ctx.get('title', '')}. {inc_ctx.get('description', '')}"
        comp = assess_investigation_complexity(
            symptoms_text=symptoms_text,
            severity=str(inc_ctx.get("severity", "medium")),
        )
        skipped_agents: list[str] = []
        if opt_policy.adaptive_routing_enabled and decision.tasks:
            routing_decisions, skipped_agents = compute_adaptive_routing(
                symptoms_text=symptoms_text,
                complexity=comp,
                policy=opt_policy,
            )
            selected_ids = {d.agent_id for d in routing_decisions if d.selected}
            if selected_ids:
                filtered_tasks = [t for t in decision.tasks if t.assigned_agent_id in selected_ids]
                if filtered_tasks:
                    decision = decision.model_copy(update={"tasks": filtered_tasks})
        await rt.emit_event(
            "optimization.policy_applied",
            {
                "policy_mode": opt_policy.mode,
                "policy_version": opt_policy.policy_version,
                "complexity_level": comp.level,
                "skipped_agents": skipped_agents,
            },
        )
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
        "FINALIZE_RCA",
        "FINALIZE_INCONCLUSIVE",
        "REQUEST_CRITIC_REVIEW",
        "RUN_ROOT_CAUSE_ANALYSIS",
        "REQUEST_RCA_CRITIC_REVIEW",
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
    # Sort by priority (ascending) and cap batch size to max_parallel_workers
    created.sort(key=lambda t: int(t.get("priority", 5)))
    if state.get("workspace_id") and created:
        from app.agent.optimization.contracts import TaskDAGNode
        from app.agent.optimization.deduplication import deduplicate_task_requests
        from app.agent.optimization.task_dag import build_validated_task_dag
        from app.api.v1.optimization import get_workspace_optimization_policy

        opt_pol = get_workspace_optimization_policy(UUID(state["workspace_id"]))
        if opt_pol.task_deduplication_enabled:
            created, _ = deduplicate_task_requests(
                created,
                workspace_id=str(state["workspace_id"]),
                investigation_id=str(state.get("investigation_id", "")),
            )
        dag = build_validated_task_dag(
            [
                TaskDAGNode(
                    task_id=str(t["task_id"]),
                    agent_id=str(t["assigned_agent_id"]),
                    priority=int(t.get("priority", 1)),
                    depends_on=[],
                )
                for t in created
            ]
        )
        await rt.emit_event(
            "optimization.dag_validated",
            {
                "policy_mode": opt_pol.mode,
                "critical_path": dag.critical_path,
                "task_count": len(created),
            },
        )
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

    mode = str(payload.get("execution_mode", "deterministic_test"))
    external_modes = ("antigravity_interactive", "antigravity_delegated", "codex_app_server")
    if mode in external_modes:
        from app.agent.contracts import SpecialistOutput
        from app.db.models import InvestigationTaskRecord

        inv_uuid = UUID(payload["investigation_id"])
        ws_uuid = UUID(payload["workspace_id"])
        async with rt.session_factory() as session:
            existing_task = (
                await session.execute(
                    select(InvestigationTaskRecord).where(
                        InvestigationTaskRecord.investigation_id == inv_uuid,
                        InvestigationTaskRecord.task_id == task["task_id"],
                    )
                )
            ).scalar_one_or_none()
            if existing_task is None:
                existing_task = InvestigationTaskRecord(
                    investigation_id=inv_uuid,
                    workspace_id=ws_uuid,
                    task_id=str(task["task_id"]),
                    fingerprint=str(
                        task.get("fingerprint") or f"ext:{inv_uuid.hex[:8]}:{task['task_id']}"
                    ),
                    assigned_agent_id=agent_id,
                    objective=str(task.get("objective", ""))[:500],
                    status="PENDING",
                    findings_json={"runtime_mode": mode},
                    evidence_refs=[],
                )
                session.add(existing_task)
                await session.commit()

            if existing_task.status not in ("COMPLETED", "FAILED", "CANCELLED"):
                await rt.emit_event(
                    "external_task.waiting",
                    {"task_id": task["task_id"], "agent_id": agent_id, "mode": mode},
                )
                interrupt({"waiting_for_external_task": task["task_id"], "agent_id": agent_id})
                # Re-query after resume to avoid detached-instance refresh errors
                reloaded = (
                    await session.execute(
                        select(InvestigationTaskRecord).where(
                            InvestigationTaskRecord.investigation_id == inv_uuid,
                            InvestigationTaskRecord.task_id == task["task_id"],
                        )
                    )
                ).scalar_one_or_none()
                if reloaded is not None:
                    existing_task = reloaded

            fj = dict(existing_task.findings_json or {})
            output = SpecialistOutput(
                task_id=existing_task.task_id,
                agent_id=agent_id,
                status="COMPLETED" if existing_task.status == "COMPLETED" else "FAILED",
                observed_facts=list(fj.get("observed_facts") or []),
                candidate_explanations=list(fj.get("candidate_explanations") or []),
                missing_information=list(fj.get("additional_evidence_requests") or []),
                evidence_refs=list(existing_task.evidence_refs or []),
                tool_calls_used=int(existing_task.tool_calls_used or 0),
                llm_calls_used=int(existing_task.llm_calls_used or 0),
                tokens_used=int(existing_task.tokens_used or 0),
                estimated_cost_usd=float(existing_task.estimated_cost_usd or 0.0),
            )
            evidence = [
                {
                    "evidence_id": ref,
                    "source_type": "external_mcp",
                    "source_name": agent_id,
                    "summary": str(fj.get("summary", ""))[:240],
                }
                for ref in output.evidence_refs
            ]
    else:
        async with rt.session_factory() as session:
            output, evidence = await runner_fn(
                task=task,
                specialist_context=specialist_ctx,
                base_exec_context=exec_ctx,
                budget=rt.budget,
                session=session,
                mode=mode,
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
    decision_type = str((state.get("last_supervisor_decision") or {}).get("decision", ""))
    updates: dict[str, Any] = {
        "pending_tasks": [],
        "active_tasks": [],
        "remaining_budget": rt.budget.snapshot(),
    }
    if decision_type == "REQUEST_ADDITIONAL_EVIDENCE":
        # Clear stale RCA review/follow-up state so Supervisor triggers fresh RCA synthesis
        updates["rca_status"] = "NOT_STARTED"
        updates["rca_review_result"] = {}
        updates["rca_follow_up_requests"] = []
    return updates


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
    if state.get("workspace_id") and decision.decision not in (
        "STOP_CANCELLED",
        "STOP_BUDGET_EXCEEDED",
    ):
        from app.agent.optimization.adaptive_reasoning import (
            assess_evidence_sufficiency_v2,
            rank_followup_by_information_gain,
        )
        from app.api.v1.optimization import get_workspace_optimization_policy

        opt_policy = get_workspace_optimization_policy(UUID(state["workspace_id"]))
        findings = list(state.get("agent_findings") or [])
        evidence_records = list(state.get("evidence_records") or [])
        contradictions = list(state.get("contradictions") or [])
        invoked_agents = {str(f.get("agent_id", "")) for f in findings if f.get("agent_id")}
        has_rc_signal = any(bool(f.get("candidate_explanations")) for f in findings)
        rem_ratio = max(
            0.0,
            1.0 - (rt.budget.supervisor_rounds / max(1, rt.budget.max_supervisor_rounds)),
        )
        suff = assess_evidence_sufficiency_v2(
            evidence_count=len(evidence_records),
            independent_groups_count=len(invoked_agents),
            has_root_cause_signal=has_rc_signal,
            all_healthy_confirmed=False,
            contradictions_count=len(contradictions),
            remaining_budget_ratio=rem_ratio,
        )
        await rt.emit_event(
            "optimization.sufficiency_evaluated",
            {
                "outcome": suff.outcome,
                "should_stop_collecting": suff.should_stop_collecting,
                "independent_groups_count": suff.independent_groups_count,
            },
        )
        if not suff.should_stop_collecting and opt_policy.mode == "optimized":
            gaps = rank_followup_by_information_gain(
                observed_metrics={},
                already_invoked=invoked_agents,
                has_root_cause_signal=has_rc_signal,
                contradictions_count=len(contradictions),
            )
            if gaps:
                await rt.emit_event(
                    "optimization.followup_ranked",
                    {
                        "top_agent": gaps[0].target_agent_id,
                        "information_gain_score": gaps[0].information_gain_score,
                        "hypothesis": gaps[0].hypothesis,
                    },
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


async def root_cause_analysis_node(state: InvestigationState) -> dict[str, Any]:
    """Execute Root Cause Agent to synthesize hypotheses, scores, and causal graph."""
    rt = _get_runtime(state)
    if await rt.is_cancelling():
        return {"cancellation_requested": True, "rca_status": "CANCELLED"}

    rca_iter = int(state.get("rca_iteration_count") or 0) + 1
    await rt.emit_event("rca.started", {"rca_iteration": rca_iter})

    existing_hyps = parse_existing_hypotheses(list(state.get("hypotheses") or []))
    existing_revs = parse_existing_revisions(list(state.get("hypothesis_revisions") or []))

    req = RootCauseAnalysisRequest(
        investigation_id=UUID(state["investigation_id"]),
        incident_id=UUID(state["incident_id"]),
        workspace_id=UUID(state["workspace_id"]),
        objective=str(state.get("investigation_objective", "")),
        incident_context=dict(state.get("incident_context") or {}),
        specialist_findings=list(state.get("agent_findings") or []),
        evidence_records=list(state.get("evidence_records") or []),
        existing_hypotheses=existing_hyps,
        existing_revisions=existing_revs,
        candidate_explanations=list(state.get("candidate_explanations") or []),
        rca_iteration=rca_iter,
        execution_mode=str(state.get("execution_mode", "deterministic_test")),
    )
    result = await run_root_cause_agent(request=req, budget=rt.budget, gateway=rt.gateway)

    # Validate any follow-up requests against policies and budget
    registry = get_agent_registry()
    existing_objs = {
        f"{t.get('assigned_agent_id')}:{' '.join(str(t.get('objective', '')).lower().split())}"
        for t in (state.get("completed_tasks") or [])
    }
    valid_follow_ups: list[FollowUpInvestigationRequest] = []
    for fu in result.follow_up_requests:
        ok, _reason = validate_follow_up_request(
            req=fu,
            registry=registry,
            budget=rt.budget,
            existing_objectives=existing_objs,
        )
        if ok:
            valid_follow_ups.append(fu)
            rt.budget.rca_follow_up_tasks_used += 1
            await rt.emit_event(
                "rca.follow_up.requested",
                {
                    "request_id": fu.request_id,
                    "requested_agent_id": fu.requested_agent_id,
                    "hypothesis_id": fu.related_hypothesis_id,
                },
            )

    for h in result.hypotheses[:3]:
        ev_type = "rca.hypothesis.created" if h.revision == 1 else "rca.hypothesis.updated"
        await rt.emit_event(
            ev_type,
            {
                "hypothesis_id": h.hypothesis_id,
                "title": h.title,
                "status": h.status,
                "support_score": h.support_score,
            },
        )
    await rt.emit_event(
        "rca.evidence.assessed",
        {
            "assessed_count": len(result.evidence_quality_assessments),
            "link_count": len(result.hypothesis_evidence),
        },
    )
    await rt.emit_event(
        "rca.hypotheses.ranked",
        {
            "hypothesis_count": len(result.hypotheses),
            "top_score": result.hypothesis_scores[0].total_score
            if result.hypothesis_scores
            else 0.0,
            "confidence_level": result.confidence_assessment.confidence_level,
        },
    )
    if result.unresolved_contradictions:
        await rt.emit_event(
            "rca.contradiction.detected",
            {"count": len(result.unresolved_contradictions)},
        )
    await rt.emit_event(
        "rca.causal_graph.updated",
        {
            "nodes": len(result.causal_graph.nodes),
            "edges": len(result.causal_graph.edges),
            "has_feedback_loop": result.causal_graph.has_feedback_loop,
        },
    )

    return {
        "hypotheses": [h.model_dump(mode="json") for h in result.hypotheses],
        "hypothesis_revisions": [r.model_dump(mode="json") for r in result.hypothesis_revisions],
        "hypothesis_evidence": [e.model_dump(mode="json") for e in result.hypothesis_evidence],
        "evidence_quality_assessments": [
            q.model_dump(mode="json") for q in result.evidence_quality_assessments
        ],
        "hypothesis_scores": [s.model_dump(mode="json") for s in result.hypothesis_scores],
        "causal_graph": result.causal_graph.model_dump(mode="json"),
        "incident_timeline": [t.model_dump(mode="json") for t in result.incident_timeline],
        "selected_root_causes": [h.model_dump(mode="json") for h in result.selected_root_causes],
        "contributing_factors": result.contributing_factors,
        "triggering_events": result.triggering_events,
        "unresolved_contradictions": [
            c.model_dump(mode="json") for c in result.unresolved_contradictions
        ],
        "confidence_assessment": result.confidence_assessment.model_dump(mode="json"),
        "rca_status": result.rca_status,
        "rca_iteration_count": rca_iter,
        "rca_review_result": {},
        "rca_follow_up_requests": [f.model_dump(mode="json") for f in valid_follow_ups],
        "llm_call_count": result.llm_calls_used,
        "token_usage": {
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "total_tokens": result.input_tokens + result.output_tokens,
        },
        "estimated_cost": result.estimated_cost_usd,
        "warnings": result.warnings,
        "remaining_budget": rt.budget.snapshot(),
    }


async def rca_critic_review_node(state: InvestigationState) -> dict[str, Any]:
    """Execute Critic Agent review of the synthesized RCA result."""
    rt = _get_runtime(state)
    if await rt.is_cancelling():
        return {"cancellation_requested": True}

    await rt.emit_event(
        "rca.review.started", {"rca_iteration": state.get("rca_iteration_count", 1)}
    )

    rca_res = RootCauseAnalysisResult(
        rca_status=state.get("rca_status", "INCONCLUSIVE"),
        hypotheses=parse_existing_hypotheses(list(state.get("hypotheses") or [])),
        hypothesis_revisions=parse_existing_revisions(
            list(state.get("hypothesis_revisions") or [])
        ),
        hypothesis_evidence=[
            item
            for item in (
                __import__(
                    "app.agent.rca.contracts", fromlist=["HypothesisEvidence"]
                ).HypothesisEvidence.model_validate(e)
                for e in (state.get("hypothesis_evidence") or [])
            )
        ],
        causal_graph=__import__(
            "app.agent.rca.contracts", fromlist=["CausalGraph"]
        ).CausalGraph.model_validate(state.get("causal_graph") or {}),
        selected_root_causes=parse_existing_hypotheses(
            list(state.get("selected_root_causes") or [])
        ),
        confidence_assessment=ConfidenceAssessment.model_validate(
            state.get("confidence_assessment") or {"confidence_level": "INSUFFICIENT_EVIDENCE"}
        ),
        follow_up_requests=[
            FollowUpInvestigationRequest.model_validate(f)
            for f in (state.get("rca_follow_up_requests") or [])
        ],
    )
    review = await run_rca_critic_review(
        rca_result=rca_res,
        evidence_records=list(state.get("evidence_records") or []),
        budget=rt.budget,
        mode=str(state.get("execution_mode", "deterministic_test")),
        gateway=rt.gateway,
    )
    await rt.emit_event(
        "rca.review.completed",
        {"verdict": review.verdict, "rationale": review.rationale},
    )
    return {
        "rca_review_result": review.model_dump(mode="json"),
        "remaining_budget": rt.budget.snapshot(),
    }


async def finalize_investigation_node(state: InvestigationState) -> dict[str, Any]:
    """Compute final investigation status and concise evidence-backed summary."""
    rt = _get_runtime(state)
    decision_dict = state.get("last_supervisor_decision") or {}
    decision_type = str(decision_dict.get("decision", ""))

    if state.get("cancellation_requested") or decision_type == "STOP_CANCELLED":
        status = "CANCELLED"
        rca_status = "CANCELLED"
        summary = "Investigation cancelled; partial evidence preserved."
    elif decision_type == "STOP_BUDGET_EXCEEDED" or rt.budget.is_exhausted():
        status = "BUDGET_EXCEEDED"
        rca_status = "BUDGET_EXCEEDED"
        summary = decision_dict.get("summary") or "Budget exhausted; partial evidence preserved."
    elif decision_type == "FINALIZE_INCONCLUSIVE" or not state.get("evidence_records"):
        status = "INCONCLUSIVE"
        rca_status = "INCONCLUSIVE"
        summary = decision_dict.get("summary") or "Insufficient evidence to conclude."
    else:
        status = "COMPLETED"
        review_verdict = str((state.get("rca_review_result") or {}).get("verdict", ""))
        rca_status = (
            "COMPLETED"
            if review_verdict == "ACCEPT" and state.get("selected_root_causes")
            else "INCONCLUSIVE"
        )
        summary = decision_dict.get("summary") or "Investigation completed with collected evidence."

    # Build immutable RootCauseReport snapshot when RCA ran or terminated
    from app.agent.rca.contracts import (
        CausalGraph,
        Contradiction,
        EvidenceQualityAssessment,
        HypothesisEvidence,
        HypothesisScore,
        TimelineEvent,
    )

    conf_raw = state.get("confidence_assessment") or {"confidence_level": "INSUFFICIENT_EVIDENCE"}
    rca_res_obj = RootCauseAnalysisResult(
        rca_status=rca_status,
        hypotheses=parse_existing_hypotheses(list(state.get("hypotheses") or [])),
        hypothesis_revisions=parse_existing_revisions(
            list(state.get("hypothesis_revisions") or [])
        ),
        hypothesis_evidence=[
            HypothesisEvidence.model_validate(e) for e in (state.get("hypothesis_evidence") or [])
        ],
        evidence_quality_assessments=[
            EvidenceQualityAssessment.model_validate(q)
            for q in (state.get("evidence_quality_assessments") or [])
        ],
        hypothesis_scores=[
            HypothesisScore.model_validate(s) for s in (state.get("hypothesis_scores") or [])
        ],
        causal_graph=CausalGraph.model_validate(state.get("causal_graph") or {}),
        incident_timeline=[
            TimelineEvent.model_validate(t) for t in (state.get("incident_timeline") or [])
        ],
        selected_root_causes=parse_existing_hypotheses(
            list(state.get("selected_root_causes") or [])
        ),
        contributing_factors=list(state.get("contributing_factors") or []),
        triggering_events=list(state.get("triggering_events") or []),
        unresolved_contradictions=[
            Contradiction.model_validate(c) for c in (state.get("unresolved_contradictions") or [])
        ],
        confidence_assessment=ConfidenceAssessment.model_validate(conf_raw),
        follow_up_requests=[
            FollowUpInvestigationRequest.model_validate(f)
            for f in (state.get("rca_follow_up_requests") or [])
        ],
    )
    critic_verdict: RCACriticVerdict = str(
        (state.get("rca_review_result") or {}).get("verdict", "INSUFFICIENT_EVIDENCE")
    )  # type: ignore[assignment]
    duration_sec = (rt.budget.deadline - rt.budget.started_at).total_seconds()
    report_obj = build_root_cause_report(
        investigation_id=str(state.get("investigation_id", "")),
        incident_id=str(state.get("incident_id", "")),
        report_version=max(1, int(state.get("rca_iteration_count") or 1)),
        incident_context=dict(state.get("incident_context") or {}),
        rca_result=rca_res_obj,
        critic_verdict=critic_verdict,
        duration_seconds=max(0.0, duration_sec),
        tool_usage=int(state.get("tool_call_count") or 0),
        token_usage=dict(state.get("token_usage") or {}),
        estimated_cost_usd=float(state.get("estimated_cost") or 0.0),
        termination_reason=str(decision_dict.get("rationale") or summary),
    )

    rca_ev = (
        "rca.completed"
        if rca_status == "COMPLETED"
        else ("rca.inconclusive" if rca_status == "INCONCLUSIVE" else "rca.failed")
    )
    await rt.emit_event(
        rca_ev,
        {
            "rca_status": rca_status,
            "report_id": report_obj.report_id,
            "confidence_level": report_obj.confidence_assessment.confidence_level,
        },
    )

    return {
        "investigation_status": status,
        "investigation_summary": summary,
        "rca_status": rca_status,
        "rca_report": report_obj.model_dump(mode="json"),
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
    builder.add_node("root_cause_analysis", root_cause_analysis_node)
    builder.add_node("rca_critic_review", rca_critic_review_node)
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
            "root_cause_analysis": "root_cause_analysis",
            "rca_critic_review": "rca_critic_review",
            "finalize_investigation": "finalize_investigation",
        },
    )
    builder.add_edge("critic_review", "supervisor_assess")
    builder.add_edge("root_cause_analysis", "supervisor_assess")
    builder.add_edge("rca_critic_review", "supervisor_assess")
    builder.add_edge("finalize_investigation", "persist_results")
    builder.add_edge("persist_results", END)

    return builder.compile(checkpointer=checkpointer)
