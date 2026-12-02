"""Workspace-scoped sandbox simulation, approval, and load-test API endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_workspace_role
from app.db.models import WorkspaceMember
from app.db.session import get_db_session
from app.schemas.incident import IncidentCreate, IncidentOut
from app.schemas.sandbox import (
    LoadTestRunOut,
    LoadTestStartIn,
    SandboxApprovalOut,
    SandboxScenarioOut,
    SandboxStatusOut,
    ScenarioActivateIn,
    ScenarioRequestActivationIn,
    SymptomIncidentCreateIn,
)
from app.services.incident_service import create_incident
from app.services.observability_service import record_audit_log
from app.services.sandbox_service import (
    approve_and_activate_scenario,
    cancel_sandbox_load_test,
    get_sandbox_load_test,
    get_sandbox_status,
    list_pending_approvals,
    list_sandbox_scenarios,
    request_scenario_activation,
    reset_sandbox,
    start_sandbox_load_test,
)

router = APIRouter(prefix="/workspaces/{workspace_id}/sandbox", tags=["sandbox"])


@router.get("/scenarios", response_model=list[SandboxScenarioOut])
async def get_scenarios(
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
) -> list[SandboxScenarioOut]:
    """List available sandbox scenarios (without ground-truth answers)."""
    return await list_sandbox_scenarios()


@router.get("/status", response_model=SandboxStatusOut)
async def get_status(
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
) -> SandboxStatusOut:
    """Return active sandbox scenario lifecycle and dependency health."""
    return await get_sandbox_status()


@router.get("/approvals", response_model=list[SandboxApprovalOut])
async def get_approvals(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[SandboxApprovalOut]:
    """List sandbox activation approval requests."""
    return await list_pending_approvals(session, workspace_id)


@router.post(
    "/scenarios/{scenario_id}/request-activation",
    response_model=SandboxApprovalOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_request_activation(
    workspace_id: UUID,
    scenario_id: str,
    payload: ScenarioRequestActivationIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SandboxApprovalOut:
    """Request approval to activate a sandbox fault scenario."""
    return await request_scenario_activation(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        scenario_id=scenario_id,
        duration_seconds=payload.duration_seconds,
    )


@router.post("/scenarios/{scenario_id}/activate", response_model=SandboxStatusOut)
async def post_activate_scenario(
    workspace_id: UUID,
    scenario_id: str,
    payload: ScenarioActivateIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SandboxStatusOut:
    """Approve and activate a sandbox scenario (enforces ALLOW_SELF_APPROVAL=false)."""
    return await approve_and_activate_scenario(
        session,
        workspace_id=workspace_id,
        approver_id=member.user_id,
        scenario_id=scenario_id,
        payload=payload,
    )


@router.post("/reset", response_model=SandboxStatusOut)
async def post_reset_sandbox(
    workspace_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SandboxStatusOut:
    """Reset any active sandbox fault back to healthy baseline."""
    return await reset_sandbox(session, workspace_id=workspace_id, actor_id=member.user_id)


@router.post(
    "/load-tests",
    response_model=LoadTestRunOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def post_start_load_test(
    workspace_id: UUID,
    payload: LoadTestStartIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LoadTestRunOut:
    """Start a bounded load test against sandbox services."""
    return await start_sandbox_load_test(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        payload=payload,
    )


@router.get("/load-tests/{run_id}", response_model=LoadTestRunOut)
async def get_load_test(
    run_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
) -> LoadTestRunOut:
    """Get load test status and measured latencies."""
    return await get_sandbox_load_test(run_id)


@router.post("/load-tests/{run_id}/cancel", response_model=LoadTestRunOut)
async def post_cancel_load_test(
    workspace_id: UUID,
    run_id: str,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LoadTestRunOut:
    """Cancel an in-progress load test."""
    return await cancel_sandbox_load_test(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        run_id=run_id,
    )


@router.post(
    "/incidents/from-symptoms",
    response_model=IncidentOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_incident_from_symptoms(
    workspace_id: UUID,
    payload: SymptomIncidentCreateIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> IncidentOut:
    """Create an incident record from observed symptoms without exposing ground truth."""
    incident = await create_incident(
        session,
        workspace_id=workspace_id,
        payload=IncidentCreate(
            project_id=payload.project_id,
            service_id=payload.service_id,
            severity=payload.severity,
            title=payload.title,
            description=payload.observed_symptoms,
        ),
    )
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="sandbox.create_incident_from_symptoms",
        target_type="incident",
        target_id=str(incident.id),
    )
    return incident
