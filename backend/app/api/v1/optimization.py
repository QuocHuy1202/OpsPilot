"""Workspace-scoped Phase 12 Optimization Policy & Telemetry REST API."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.optimization.complexity import assess_investigation_complexity
from app.agent.optimization.contracts import (
    OptimizationPolicy,
    OptimizationTelemetry,
    ReasoningProvenance,
    TaskDAGNode,
)
from app.agent.optimization.contribution import compute_agent_contributions
from app.agent.optimization.deduplication import deduplicate_task_requests
from app.agent.optimization.routing import compute_adaptive_routing
from app.agent.optimization.stopping import assess_evidence_sufficiency
from app.agent.optimization.task_dag import build_validated_task_dag
from app.core.config import get_settings
from app.core.deps import require_workspace_role
from app.core.exceptions import NotFoundError
from app.db.models import Incident, Investigation, InvestigationTaskRecord, WorkspaceMember
from app.db.session import get_db_session
from app.services.observability_service import record_audit_log

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["optimization"])

_WORKSPACE_POLICIES: dict[str, OptimizationPolicy] = {}


def get_workspace_optimization_policy(workspace_id: UUID) -> OptimizationPolicy:
    """Return active workspace OptimizationPolicy (defaults to Settings)."""
    key = str(workspace_id)
    if key not in _WORKSPACE_POLICIES:
        cfg = get_settings()
        is_opt = cfg.optimization_policy_mode in ("optimized", "experimental")
        _WORKSPACE_POLICIES[key] = OptimizationPolicy(
            policy_version=cfg.optimization_policy_version,
            mode=cfg.optimization_policy_mode,
            adaptive_routing_enabled=is_opt,
            task_deduplication_enabled=is_opt,
            evidence_caching_enabled=is_opt,
            context_compression_enabled=is_opt,
            early_stopping_enabled=is_opt,
            safety_controls_locked=True,
        )
    return _WORKSPACE_POLICIES[key]


@router.get("/optimization/policy", response_model=OptimizationPolicy)
async def get_optimization_policy(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
) -> OptimizationPolicy:
    """Return current workspace optimization policy."""
    return get_workspace_optimization_policy(workspace_id)


@router.put("/optimization/policy", response_model=OptimizationPolicy)
async def update_optimization_policy(
    workspace_id: UUID,
    payload: OptimizationPolicy,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> OptimizationPolicy:
    """Update workspace optimization policy while keeping mandatory safety controls locked."""
    enforced = payload.model_copy(update={"safety_controls_locked": True})
    _WORKSPACE_POLICIES[str(workspace_id)] = enforced
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="optimization.policy_updated",
        target_type="workspace",
        target_id=str(workspace_id),
        metadata={"mode": enforced.mode, "policy_version": enforced.policy_version},
    )
    await session.commit()
    return enforced


@router.get(
    "/investigations/{investigation_id}/optimization",
    response_model=OptimizationTelemetry,
)
async def get_investigation_optimization_telemetry(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> OptimizationTelemetry:
    """Return complexity, adaptive routing, task DAG, contributions, and reasoning provenance."""
    inv = (
        await session.execute(
            select(Investigation).where(
                Investigation.id == investigation_id,
                Investigation.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if inv is None:
        raise NotFoundError("Investigation not found")

    inc = (
        await session.execute(select(Incident).where(Incident.id == inv.incident_id))
    ).scalar_one()

    tasks = list(
        (
            await session.execute(
                select(InvestigationTaskRecord)
                .where(InvestigationTaskRecord.investigation_id == inv.id)
                .order_by(InvestigationTaskRecord.created_at.asc())
            )
        ).scalars()
    )

    policy = get_workspace_optimization_policy(workspace_id)
    symptoms_text = f"{inc.title}. {inc.description}"
    complexity = assess_investigation_complexity(
        symptoms_text=symptoms_text,
        severity=inc.severity,
        contradictions_count=len(inv.contradictions or []),
        evidence_count=len(inv.evidence_records or []),
    )
    routing, skipped = compute_adaptive_routing(
        symptoms_text=symptoms_text,
        complexity=complexity,
        policy=policy,
    )

    task_dicts: list[dict[str, Any]] = [
        {
            "task_id": t.task_id,
            "assigned_agent_id": t.assigned_agent_id,
            "objective": t.objective,
            "status": t.status,
            "tool_calls_used": t.tool_calls_used,
            "evidence_refs": list(t.evidence_refs or []),
        }
        for t in tasks
    ]
    _, deduped_count = deduplicate_task_requests(
        task_dicts,
        workspace_id=str(workspace_id),
        investigation_id=str(inv.id),
    )

    dag_nodes = [
        TaskDAGNode(
            task_id=t.task_id,
            agent_id=t.assigned_agent_id,
            status=t.status,
            priority=1,
            depends_on=[],
        )
        for t in tasks
    ]
    dag_summary = build_validated_task_dag(dag_nodes) if dag_nodes else None

    ev_refs = {str(r) for t in tasks for r in (t.evidence_refs or [])}
    groups = {t.assigned_agent_id for t in tasks if t.evidence_refs}
    sufficiency = assess_evidence_sufficiency(
        evidence_count=len(ev_refs),
        independent_groups_count=len(groups),
        contradictions_count=len(inv.contradictions or []),
        remaining_budget_ratio=1.0,
        policy=policy,
    )
    contributions = compute_agent_contributions(task_dicts)

    prov: dict[str, ReasoningProvenance] = {}
    if inv.execution_mode == "deterministic_test":
        prov = {t.assigned_agent_id: "DETERMINISTIC_TEST_REASONING" for t in tasks}
    elif inv.execution_mode in (
        "antigravity_interactive",
        "antigravity_delegated",
        "codex_app_server",
    ):
        prov = {
            t.assigned_agent_id: (
                "REAL_EXTERNAL_AGENT_REASONING"
                if t.status == "COMPLETED"
                else "UNAVAILABLE_REASONING"
            )
            for t in tasks
        }

    return OptimizationTelemetry(
        policy=policy,
        complexity=complexity,
        routing_decisions=routing,
        skipped_agents=skipped,
        task_dag=dag_summary,
        deduplicated_tasks_count=deduped_count,
        sufficiency=sufficiency,
        contributions=contributions,
        reasoning_provenance=prov,
    )
