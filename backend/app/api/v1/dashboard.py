"""Workspace-scoped Phase 8 Dashboard, Agent Studio, Search, and Observability APIs."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.registry import get_agent_registry
from app.core.config import get_settings
from app.core.deps import require_workspace_role
from app.core.exceptions import NotFoundError
from app.core.redaction import redact_text
from app.db.models import (
    AuditLog,
    Incident,
    Investigation,
    InvestigationTaskRecord,
    MemoryRecordDB,
    RCAReportRecord,
    RemediationApprovalRecord,
    RemediationPlanRecord,
    Service,
    ToolCall,
    VerificationRunRecord,
    WorkspaceMember,
)
from app.db.session import get_db_session
from app.services.sandbox_service import get_sandbox_status
from app.tools.catalog import get_tool_registry

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["dashboard"])


class OverviewCounts(BaseModel):
    """Exact workspace counts strictly separating agent-remediated from blocked/cleanup outcomes."""

    total_incidents: int = 0
    open_incidents: int = 0
    active_investigations: int = 0
    completed_investigations: int = 0
    pending_approvals: int = 0
    agent_remediated_recoveries: int = 0
    human_remediated_recoveries: int = 0
    external_or_cleanup_recoveries: int = 0
    blocked_remediations: int = 0
    total_memories: int = 0
    verified_memories: int = 0


class DashboardOverviewOut(BaseModel):
    """Top-level Operations Overview response."""

    workspace_id: UUID
    window: str
    generated_at: datetime
    counts: OverviewCounts
    incident_severity_breakdown: dict[str, int] = Field(default_factory=dict)
    investigation_status_breakdown: dict[str, int] = Field(default_factory=dict)
    recovery_attribution_breakdown: dict[str, int] = Field(default_factory=dict)
    recent_incidents: list[dict[str, Any]] = Field(default_factory=list)
    recent_investigations: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class AgentAnalyticsItemOut(BaseModel):
    """Per-agent registry definition combined with persisted runtime metrics."""

    agent_id: str
    name: str
    version: str
    model_role: str
    description: str
    responsibilities: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    enabled: bool = True
    total_invocations: int = 0
    completed_count: int = 0
    failed_count: int = 0
    deterministic_test_invocations: int = 0
    litellm_invocations: int = 0
    total_tool_calls: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0


class GraphNodeOut(BaseModel):
    """Sanitized node for Agent Studio / Investigation Graph."""

    id: str
    label: str
    role: str
    status: str
    task_id: str | None = None
    execution_mode: str = "static"
    tool_calls_used: int = 0
    llm_calls_used: int = 0
    tokens_used: int = 0
    estimated_cost_usd: float = 0.0
    evidence_count: int = 0
    summary: str = ""
    allowed_tools: list[str] = Field(default_factory=list)


class GraphEdgeOut(BaseModel):
    """Directed edge in the hierarchical Supervisor-Worker graph."""

    id: str
    source: str
    target: str
    label: str
    edge_type: str = "delegation"


class AgentGraphSnapshotOut(BaseModel):
    """Graph snapshot distinguishing static registry topology from runtime execution."""

    investigation_id: UUID
    investigation_status: str
    execution_mode: str
    is_static_preview: bool = False
    nodes: list[GraphNodeOut] = Field(default_factory=list)
    edges: list[GraphEdgeOut] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def _window_cutoff(window: str) -> datetime | None:
    now = datetime.now(UTC)
    if window == "24h":
        return now - timedelta(hours=24)
    if window == "7d":
        return now - timedelta(days=7)
    if window == "30d":
        return now - timedelta(days=30)
    return None


@router.get("/dashboard/overview", response_model=DashboardOverviewOut)
async def get_dashboard_overview(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    window: Annotated[Literal["24h", "7d", "30d", "all"], Query()] = "7d",
) -> DashboardOverviewOut:
    """Return workspace-scoped operational metrics without inflating recovery attribution."""
    cutoff = _window_cutoff(window)

    inc_stmt = select(Incident).where(Incident.workspace_id == workspace_id)
    inv_stmt = select(Investigation).where(Investigation.workspace_id == workspace_id)
    ver_stmt = select(VerificationRunRecord).where(
        VerificationRunRecord.workspace_id == workspace_id
    )
    plan_stmt = select(RemediationPlanRecord).where(
        RemediationPlanRecord.workspace_id == workspace_id
    )
    app_stmt = select(RemediationApprovalRecord).where(
        RemediationApprovalRecord.workspace_id == workspace_id,
        RemediationApprovalRecord.status == "PENDING",
    )
    mem_stmt = select(MemoryRecordDB).where(MemoryRecordDB.workspace_id == workspace_id)

    if cutoff is not None:
        inc_stmt = inc_stmt.where(Incident.created_at >= cutoff)
        inv_stmt = inv_stmt.where(Investigation.created_at >= cutoff)
        ver_stmt = ver_stmt.where(VerificationRunRecord.created_at >= cutoff)
        plan_stmt = plan_stmt.where(RemediationPlanRecord.created_at >= cutoff)

    incidents = list(
        (await session.execute(inc_stmt.order_by(desc(Incident.created_at)))).scalars()
    )
    investigations = list(
        (await session.execute(inv_stmt.order_by(desc(Investigation.created_at)))).scalars()
    )
    ver_runs = list((await session.execute(ver_stmt)).scalars())
    plans = list((await session.execute(plan_stmt)).scalars())
    pending_approvals = list((await session.execute(app_stmt)).scalars())
    memories = list((await session.execute(mem_stmt)).scalars())

    sev_breakdown: dict[str, int] = {}
    open_incidents = 0
    for inc in incidents:
        sev_breakdown[inc.severity] = sev_breakdown.get(inc.severity, 0) + 1
        if inc.status not in ("RESOLVED", "CLOSED"):
            open_incidents += 1

    inv_breakdown: dict[str, int] = {}
    active_inv = 0
    completed_inv = 0
    for inv in investigations:
        inv_breakdown[inv.status] = inv_breakdown.get(inv.status, 0) + 1
        if inv.status in ("PENDING", "RUNNING", "WAITING_APPROVAL"):
            active_inv += 1
        elif inv.status == "COMPLETED":
            completed_inv += 1

    attr_breakdown: dict[str, int] = {}
    agent_rec = 0
    human_rec = 0
    ext_cleanup = 0
    for vr in ver_runs:
        rec = (vr.report_json or {}).get("recovery") or {}
        attr = str(rec.get("recovery_attribution", "RECOVERY_NOT_CONFIRMED"))
        attr_breakdown[attr] = attr_breakdown.get(attr, 0) + 1
        if vr.recovery_classification == "VERIFIED_RECOVERED":
            if attr == "AGENT_REMEDIATED":
                agent_rec += 1
            elif attr == "HUMAN_REMEDIATED":
                human_rec += 1
            elif attr in ("EXTERNAL_RECOVERY", "EVALUATOR_CLEANUP"):
                ext_cleanup += 1
        elif attr in ("EXTERNAL_RECOVERY", "EVALUATOR_CLEANUP"):
            ext_cleanup += 1

    blocked_rem = sum(
        1 for p in plans if str((p.eligibility_json or {}).get("status", "")) == "BLOCKED"
    )
    verified_mem = sum(1 for m in memories if m.status == "VERIFIED")

    settings = get_settings()
    limitations: list[str] = []
    if not settings.llm_api_key:
        limitations.append(
            "LLM_API_KEY is not configured; live investigations default to deterministic_test mode."
        )
    if not settings.memory_embeddings_enabled:
        limitations.append(
            "MEMORY_EMBEDDINGS_ENABLED=false; memory retrieval uses deterministic lexical matching."
        )

    return DashboardOverviewOut(
        workspace_id=workspace_id,
        window=window,
        generated_at=datetime.now(UTC),
        counts=OverviewCounts(
            total_incidents=len(incidents),
            open_incidents=open_incidents,
            active_investigations=active_inv,
            completed_investigations=completed_inv,
            pending_approvals=len(pending_approvals),
            agent_remediated_recoveries=agent_rec,
            human_remediated_recoveries=human_rec,
            external_or_cleanup_recoveries=ext_cleanup,
            blocked_remediations=blocked_rem,
            total_memories=len(memories),
            verified_memories=verified_mem,
        ),
        incident_severity_breakdown=sev_breakdown,
        investigation_status_breakdown=inv_breakdown,
        recovery_attribution_breakdown=attr_breakdown,
        recent_incidents=[
            {
                "id": str(i.id),
                "title": redact_text(i.title),
                "severity": i.severity,
                "status": i.status,
                "created_at": i.created_at.isoformat(),
            }
            for i in incidents[:8]
        ],
        recent_investigations=[
            {
                "id": str(inv.id),
                "incident_id": str(inv.incident_id),
                "status": inv.status,
                "execution_mode": inv.execution_mode,
                "summary": redact_text(inv.summary[:180]),
                "created_at": inv.created_at.isoformat(),
            }
            for inv in investigations[:8]
        ],
        limitations=limitations,
    )


@router.get("/dashboard/agents", response_model=list[AgentAnalyticsItemOut])
async def get_dashboard_agents(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[AgentAnalyticsItemOut]:
    """Return all registered agents with workspace-scoped invocation & cost telemetry."""
    registry = get_agent_registry()
    rows = (
        await session.execute(
            select(InvestigationTaskRecord, Investigation.execution_mode)
            .join(Investigation, InvestigationTaskRecord.investigation_id == Investigation.id)
            .where(InvestigationTaskRecord.workspace_id == workspace_id)
        )
    ).all()

    stats: dict[str, dict[str, Any]] = {}
    for task, mode in rows:
        entry = stats.setdefault(
            task.assigned_agent_id,
            {
                "total": 0,
                "completed": 0,
                "failed": 0,
                "det": 0,
                "litellm": 0,
                "tools": 0,
                "tokens": 0,
                "cost": 0.0,
            },
        )
        entry["total"] += 1
        if task.status == "COMPLETED":
            entry["completed"] += 1
        elif task.status in ("FAILED", "TIMED_OUT", "CANCELLED"):
            entry["failed"] += 1
        if mode == "litellm":
            entry["litellm"] += 1
        else:
            entry["det"] += 1
        entry["tools"] += int(task.tool_calls_used or 0)
        entry["tokens"] += int(task.tokens_used or 0)
        entry["cost"] += float(task.estimated_cost_usd or 0.0)

    out: list[AgentAnalyticsItemOut] = []
    for agent in registry.list_agents(include_disabled=True):
        s = stats.get(agent.agent_id, {})
        out.append(
            AgentAnalyticsItemOut(
                agent_id=agent.agent_id,
                name=agent.name,
                version=agent.version,
                model_role=agent.model_role,
                description=agent.description,
                responsibilities=list(agent.responsibilities),
                allowed_tools=list(agent.allowed_tools),
                enabled=agent.enabled,
                total_invocations=int(s.get("total", 0)),
                completed_count=int(s.get("completed", 0)),
                failed_count=int(s.get("failed", 0)),
                deterministic_test_invocations=int(s.get("det", 0)),
                litellm_invocations=int(s.get("litellm", 0)),
                total_tool_calls=int(s.get("tools", 0)),
                total_tokens=int(s.get("tokens", 0)),
                estimated_cost_usd=round(float(s.get("cost", 0.0)), 6),
            )
        )
    return out


@router.get("/dashboard/services", response_model=dict[str, Any])
async def get_dashboard_services(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return monitored workspace services, open incident counts, and live sandbox health."""
    services = list(
        (
            await session.execute(select(Service).where(Service.workspace_id == workspace_id))
        ).scalars()
    )
    incidents = list(
        (
            await session.execute(
                select(Incident).where(
                    Incident.workspace_id == workspace_id,
                    Incident.status.notin_(["RESOLVED", "CLOSED"]),
                )
            )
        ).scalars()
    )
    open_by_svc: dict[UUID, int] = {}
    for inc in incidents:
        if inc.service_id:
            open_by_svc[inc.service_id] = open_by_svc.get(inc.service_id, 0) + 1

    sandbox_status: dict[str, Any] = {"status": "unavailable"}
    try:
        sb = await get_sandbox_status()
        sandbox_status = sb.model_dump(mode="json")
    except Exception as exc:  # noqa: BLE001
        sandbox_status = {"status": "unavailable", "error": str(exc)}

    return {
        "workspace_id": str(workspace_id),
        "services": [
            {
                "id": str(s.id),
                "project_id": str(s.project_id),
                "name": s.name,
                "environment": s.environment,
                "open_incidents": open_by_svc.get(s.id, 0),
                "metadata": s.metadata_json,
            }
            for s in services
        ],
        "sandbox_status": sandbox_status,
    }


@router.get("/dashboard/usage", response_model=dict[str, Any])
async def get_dashboard_usage(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return LLM token/cost analytics separating deterministic_test from litellm runs."""
    settings = get_settings()
    rows = (
        await session.execute(
            select(InvestigationTaskRecord, Investigation.execution_mode)
            .join(Investigation, InvestigationTaskRecord.investigation_id == Investigation.id)
            .where(InvestigationTaskRecord.workspace_id == workspace_id)
        )
    ).all()
    tool_calls = list(
        (
            await session.execute(
                select(ToolCall)
                .where(ToolCall.workspace_id == workspace_id)
                .order_by(desc(ToolCall.created_at))
                .limit(200)
            )
        ).scalars()
    )

    by_mode: dict[str, dict[str, Any]] = {}
    by_agent: dict[str, dict[str, Any]] = {}
    for task, mode in rows:
        m = by_mode.setdefault(mode, {"tasks": 0, "tokens": 0, "cost_usd": 0.0, "llm_calls": 0})
        m["tasks"] += 1
        m["tokens"] += int(task.tokens_used or 0)
        m["cost_usd"] = round(m["cost_usd"] + float(task.estimated_cost_usd or 0.0), 6)
        m["llm_calls"] += int(task.llm_calls_used or 0)

        a = by_agent.setdefault(
            task.assigned_agent_id,
            {"agent_id": task.assigned_agent_id, "tokens": 0, "cost_usd": 0.0, "tool_calls": 0},
        )
        a["tokens"] += int(task.tokens_used or 0)
        a["cost_usd"] = round(a["cost_usd"] + float(task.estimated_cost_usd or 0.0), 6)
        a["tool_calls"] += int(task.tool_calls_used or 0)

    litellm_tokens = by_mode.get("litellm", {}).get("tokens", 0)
    if litellm_tokens > 0:
        tracking_status = "TRACKED_LITELLM"
    elif not settings.llm_api_key:
        tracking_status = "UNAVAILABLE_NO_LLM_KEY"
    else:
        tracking_status = "DETERMINISTIC_TEST_ONLY"

    return {
        "workspace_id": str(workspace_id),
        "cost_tracking_status": tracking_status,
        "llm_configured": bool(settings.llm_api_key),
        "by_execution_mode": by_mode,
        "by_agent": sorted(by_agent.values(), key=lambda x: x["tokens"], reverse=True),
        "tool_call_summary": {
            "recent_count": len(tool_calls),
            "avg_duration_ms": round(sum(t.duration_ms for t in tool_calls) / len(tool_calls), 1)
            if tool_calls
            else 0.0,
            "error_count": sum(1 for t in tool_calls if t.status != "SUCCEEDED"),
        },
    }


@router.get("/dashboard/search", response_model=dict[str, Any])
async def global_dashboard_search(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    q: Annotated[str, Query(min_length=1, max_length=120)],
) -> dict[str, Any]:
    """Workspace-scoped search across incidents, investigations, memories, and registered tools."""
    term = q.strip().lower()

    incidents = list(
        (
            await session.execute(
                select(Incident)
                .where(Incident.workspace_id == workspace_id)
                .order_by(desc(Incident.created_at))
                .limit(100)
            )
        ).scalars()
    )
    investigations = list(
        (
            await session.execute(
                select(Investigation)
                .where(Investigation.workspace_id == workspace_id)
                .order_by(desc(Investigation.created_at))
                .limit(100)
            )
        ).scalars()
    )
    memories = list(
        (
            await session.execute(
                select(MemoryRecordDB)
                .where(MemoryRecordDB.workspace_id == workspace_id)
                .order_by(desc(MemoryRecordDB.created_at))
                .limit(100)
            )
        ).scalars()
    )

    matched_incidents = [
        {
            "id": str(i.id),
            "title": redact_text(i.title),
            "severity": i.severity,
            "status": i.status,
        }
        for i in incidents
        if term in i.title.lower() or term in i.description.lower()
    ][:10]

    matched_investigations = [
        {
            "id": str(inv.id),
            "incident_id": str(inv.incident_id),
            "status": inv.status,
            "summary": redact_text(inv.summary[:160]),
        }
        for inv in investigations
        if term in inv.objective.lower() or term in inv.summary.lower()
    ][:10]

    matched_memories = [
        {
            "id": str(m.id),
            "memory_type": m.memory_type,
            "title": redact_text(m.title),
            "status": m.status,
        }
        for m in memories
        if term in m.title.lower() or term in m.summary.lower()
    ][:10]

    matched_tools = [
        {
            "name": t.name,
            "category": t.category,
            "description": t.description,
        }
        for t in get_tool_registry().list_tools()
        if term in t.name.lower() or term in t.description.lower()
    ][:10]

    return {
        "query": redact_text(q),
        "incidents": matched_incidents,
        "investigations": matched_investigations,
        "memories": matched_memories,
        "tools": matched_tools,
    }


@router.get("/investigations/{investigation_id}/graph", response_model=AgentGraphSnapshotOut)
async def get_investigation_graph(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AgentGraphSnapshotOut:
    """Return sanitized Hierarchical Multi-Agent graph for an investigation."""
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

    tasks = list(
        (
            await session.execute(
                select(InvestigationTaskRecord)
                .where(InvestigationTaskRecord.investigation_id == inv.id)
                .order_by(InvestigationTaskRecord.created_at.asc())
            )
        ).scalars()
    )
    rca = (
        await session.execute(
            select(RCAReportRecord)
            .where(RCAReportRecord.investigation_id == inv.id)
            .order_by(desc(RCAReportRecord.created_at))
        )
    ).scalar_one_or_none()
    rem_plan = (
        await session.execute(
            select(RemediationPlanRecord)
            .where(RemediationPlanRecord.investigation_id == inv.id)
            .order_by(desc(RemediationPlanRecord.created_at))
        )
    ).scalar_one_or_none()
    ver_run = (
        await session.execute(
            select(VerificationRunRecord)
            .where(VerificationRunRecord.investigation_id == inv.id)
            .order_by(desc(VerificationRunRecord.created_at))
        )
    ).scalar_one_or_none()

    registry = get_agent_registry()
    reg_map = {str(a.agent_id): a for a in registry.list_agents(include_disabled=True)}

    nodes: list[GraphNodeOut] = [
        GraphNodeOut(
            id="supervisor",
            label="Supervisor Agent",
            role="supervisor",
            status=inv.status,
            execution_mode=inv.execution_mode,
            summary=redact_text(inv.summary[:160]) if inv.summary else inv.objective[:160],
        )
    ]
    edges: list[GraphEdgeOut] = []

    if not tasks:
        for agent in registry.list_specialists():
            nodes.append(
                GraphNodeOut(
                    id=agent.agent_id,
                    label=agent.name,
                    role=agent.model_role,
                    status="IDLE",
                    execution_mode="static",
                    summary=agent.description,
                    allowed_tools=list(agent.allowed_tools),
                )
            )
            edges.append(
                GraphEdgeOut(
                    id=f"e-sup-{agent.agent_id}",
                    source="supervisor",
                    target=agent.agent_id,
                    label="registered",
                    edge_type="static",
                )
            )
        return AgentGraphSnapshotOut(
            investigation_id=inv.id,
            investigation_status=inv.status,
            execution_mode=inv.execution_mode,
            is_static_preview=True,
            nodes=nodes,
            edges=edges,
            limitations=[
                "No specialist tasks executed yet; showing static registered architecture."
            ],
        )

    seen_agents: set[str] = {"supervisor"}
    for t in tasks:
        agent_def = reg_map.get(t.assigned_agent_id)
        node_id = t.assigned_agent_id
        if node_id not in seen_agents:
            seen_agents.add(node_id)
            nodes.append(
                GraphNodeOut(
                    id=node_id,
                    label=agent_def.name if agent_def else node_id,
                    role=agent_def.model_role if agent_def else "specialist",
                    status=t.status,
                    task_id=t.task_id,
                    execution_mode=inv.execution_mode,
                    tool_calls_used=t.tool_calls_used,
                    llm_calls_used=t.llm_calls_used,
                    tokens_used=t.tokens_used,
                    estimated_cost_usd=t.estimated_cost_usd,
                    evidence_count=len(t.evidence_refs or []),
                    summary=redact_text(
                        str((t.findings_json or {}).get("summary", t.objective))[:160]
                    ),
                    allowed_tools=list(agent_def.allowed_tools) if agent_def else [],
                )
            )
            edges.append(
                GraphEdgeOut(
                    id=f"e-sup-{node_id}",
                    source="supervisor",
                    target=node_id,
                    label=t.status.lower(),
                    edge_type="delegation",
                )
            )

    if rca is not None:
        nodes.append(
            GraphNodeOut(
                id="root_cause_agent",
                label="Root Cause Analysis Agent",
                role="rca",
                status=rca.rca_status,
                execution_mode=inv.execution_mode,
                summary=redact_text(rca.executive_summary[:160]),
            )
        )
        edges.append(
            GraphEdgeOut(
                id="e-sup-rca",
                source="supervisor",
                target="root_cause_agent",
                label=rca.rca_status.lower(),
                edge_type="handoff",
            )
        )

    if rem_plan is not None:
        elig_status = str((rem_plan.eligibility_json or {}).get("status", rem_plan.status))
        nodes.append(
            GraphNodeOut(
                id="remediation_agent",
                label="Remediation Agent",
                role="remediation",
                status=elig_status,
                execution_mode=inv.execution_mode,
                summary=f"Eligibility: {elig_status}",
            )
        )
        edges.append(
            GraphEdgeOut(
                id="e-rca-rem",
                source="root_cause_agent" if rca is not None else "supervisor",
                target="remediation_agent",
                label="remediation handoff",
                edge_type="handoff",
            )
        )

    if ver_run is not None:
        nodes.append(
            GraphNodeOut(
                id="verification_agent",
                label="Verification Agent",
                role="verification",
                status=ver_run.recovery_classification,
                execution_mode=inv.execution_mode,
                summary=f"Recovery: {ver_run.recovery_classification}",
            )
        )
        edges.append(
            GraphEdgeOut(
                id="e-rem-ver",
                source="remediation_agent" if rem_plan is not None else "supervisor",
                target="verification_agent",
                label="verification handoff",
                edge_type="handoff",
            )
        )

    return AgentGraphSnapshotOut(
        investigation_id=inv.id,
        investigation_status=inv.status,
        execution_mode=inv.execution_mode,
        is_static_preview=False,
        nodes=nodes,
        edges=edges,
    )


@router.get("/remediation/approvals", response_model=list[dict[str, Any]])
async def list_remediation_approvals(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[dict[str, Any]]:
    """List workspace remediation approvals bound to exact plan_hash and target service."""
    rows = (
        await session.execute(
            select(RemediationApprovalRecord, RemediationPlanRecord)
            .join(
                RemediationPlanRecord,
                RemediationApprovalRecord.plan_id == RemediationPlanRecord.plan_id,
            )
            .where(RemediationApprovalRecord.workspace_id == workspace_id)
            .order_by(desc(RemediationApprovalRecord.created_at))
            .limit(100)
        )
    ).all()

    items: list[dict[str, Any]] = []
    for app, plan in rows:
        steps = (plan.plan_json or {}).get("steps") or []
        action_id = str(steps[0].get("action_id", "")) if steps else ""
        items.append(
            {
                "id": str(app.id),
                "plan_record_id": str(plan.id),
                "investigation_id": str(plan.investigation_id),
                "incident_id": str(plan.incident_id),
                "plan_version": app.plan_version,
                "plan_hash": app.plan_hash,
                "status": app.status,
                "action_id": action_id,
                "eligibility_status": str((plan.eligibility_json or {}).get("status", plan.status)),
                "requested_by": str(app.requested_by),
                "approved_by": str(app.decided_by) if app.decided_by else None,
                "reason": redact_text(app.decision_reason),
                "expires_at": app.expires_at.isoformat() if app.expires_at else None,
                "created_at": app.created_at.isoformat(),
            }
        )
    return items


@router.get("/observability/summary", response_model=dict[str, Any])
async def get_observability_summary(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return sanitized audit logs, recent tool-call traces, and Prometheus/OTel config."""
    settings = get_settings()
    logs = list(
        (
            await session.execute(
                select(AuditLog)
                .where(AuditLog.workspace_id == workspace_id)
                .order_by(desc(AuditLog.created_at))
                .limit(50)
            )
        ).scalars()
    )
    tool_calls = list(
        (
            await session.execute(
                select(ToolCall)
                .where(ToolCall.workspace_id == workspace_id)
                .order_by(desc(ToolCall.created_at))
                .limit(50)
            )
        ).scalars()
    )
    return {
        "workspace_id": str(workspace_id),
        "prometheus_url": settings.prometheus_url,
        "audit_logs": [
            {
                "id": str(log.id),
                "action": log.action,
                "target_type": log.target_type,
                "target_id": log.target_id,
                "metadata": log.metadata_json,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ],
        "tool_traces": [
            {
                "id": str(tc.id),
                "trace_id": tc.trace_id,
                "request_id": tc.request_id,
                "tool_name": tc.tool_name,
                "status": tc.status,
                "duration_ms": tc.duration_ms,
                "execution_source": tc.execution_source,
                "created_at": tc.created_at.isoformat(),
            }
            for tc in tool_calls
        ],
    }
