"""Service layer for sandbox orchestration, approval enforcement, and audit logging."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, ForbiddenError, NotFoundError
from app.db.models import SandboxApproval
from app.schemas.sandbox import (
    LoadTestRunOut,
    LoadTestStartIn,
    SandboxApprovalOut,
    SandboxScenarioOut,
    SandboxStatusOut,
    ScenarioActivateIn,
)
from app.services.observability_service import record_audit_log


def _require_sandbox_enabled() -> None:
    settings = get_settings()
    if settings.app_env not in ("development", "test") or not settings.enable_sandbox_lab:
        raise ForbiddenError("Sandbox Lab is disabled in this environment")
    if settings.allow_production_mutations:
        raise ForbiddenError("Production mutations are forbidden")


def compute_scenario_plan_hash(
    *, workspace_id: UUID, scenario_id: str, duration_seconds: int
) -> str:
    """Compute deterministic SHA-256 hash binding approval to exact scenario parameters."""
    canonical = json.dumps(
        {
            "workspace_id": str(workspace_id),
            "scenario_id": scenario_id,
            "duration_seconds": duration_seconds,
        },
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def _executor_request(
    method: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
) -> Any:
    settings = get_settings()
    headers = {"X-Sandbox-Token": settings.internal_sandbox_token}
    async with httpx.AsyncClient(base_url=settings.sandbox_executor_url, timeout=10.0) as client:
        try:
            resp = await client.request(method, path, headers=headers, json=json_body)
        except httpx.RequestError as exc:
            raise AppError(
                code="SANDBOX_UNAVAILABLE",
                message="Sandbox executor service is unreachable",
                status_code=503,
            ) from exc

    if resp.status_code == 409:
        detail = resp.json().get("detail", "Conflicting sandbox operation")
        raise ConflictError(str(detail))
    if resp.status_code == 404:
        detail = resp.json().get("detail", "Sandbox resource not found")
        raise NotFoundError(str(detail))
    if resp.status_code >= 400:
        detail = resp.json().get("detail", "Sandbox executor rejected request")
        raise AppError(code="SANDBOX_ERROR", message=str(detail), status_code=resp.status_code)
    return resp.json()


async def list_sandbox_scenarios() -> list[SandboxScenarioOut]:
    """Fetch scenario catalog from sandbox-executor."""
    _require_sandbox_enabled()
    data = await _executor_request("GET", "/scenarios")
    return [SandboxScenarioOut(**item) for item in data]


async def get_sandbox_status() -> SandboxStatusOut:
    """Fetch current sandbox lifecycle and health status."""
    _require_sandbox_enabled()
    data = await _executor_request("GET", "/status")
    return SandboxStatusOut(**data)


async def list_pending_approvals(
    session: AsyncSession,
    workspace_id: UUID,
) -> list[SandboxApprovalOut]:
    """List recent sandbox activation approval records for the workspace."""
    _require_sandbox_enabled()
    rows = (
        (
            await session.execute(
                select(SandboxApproval)
                .where(SandboxApproval.workspace_id == workspace_id)
                .order_by(SandboxApproval.created_at.desc())
                .limit(20)
            )
        )
        .scalars()
        .all()
    )
    return [
        SandboxApprovalOut(
            id=r.id,
            workspace_id=r.workspace_id,
            scenario_id=r.scenario_id,
            plan_hash=r.plan_hash,
            requested_by=r.requested_by,
            approved_by=r.approved_by,
            status=r.status,
            expires_at=r.expires_at,
        )
        for r in rows
    ]


async def request_scenario_activation(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    actor_id: UUID,
    scenario_id: str,
    duration_seconds: int,
) -> SandboxApprovalOut:
    """Create a pending approval record bound to exact scenario parameters."""
    _require_sandbox_enabled()
    plan_hash = compute_scenario_plan_hash(
        workspace_id=workspace_id,
        scenario_id=scenario_id,
        duration_seconds=duration_seconds,
    )
    approval = SandboxApproval(
        workspace_id=workspace_id,
        scenario_id=scenario_id,
        plan_hash=plan_hash,
        requested_by=actor_id,
        status="pending",
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )
    session.add(approval)
    await session.flush()

    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="sandbox.request_activation",
        target_type="sandbox_scenario",
        target_id=scenario_id,
        metadata={"approval_id": str(approval.id), "plan_hash": plan_hash},
    )

    return SandboxApprovalOut(
        id=approval.id,
        workspace_id=approval.workspace_id,
        scenario_id=approval.scenario_id,
        plan_hash=approval.plan_hash,
        requested_by=approval.requested_by,
        approved_by=approval.approved_by,
        status=approval.status,
        expires_at=approval.expires_at,
    )


async def approve_and_activate_scenario(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    approver_id: UUID,
    scenario_id: str,
    payload: ScenarioActivateIn,
) -> SandboxStatusOut:
    """Enforce separation of duties, approval hash/expiry, and activate scenario."""
    _require_sandbox_enabled()
    settings = get_settings()

    approval = (
        await session.execute(
            select(SandboxApproval).where(
                SandboxApproval.id == payload.approval_id,
                SandboxApproval.workspace_id == workspace_id,
                SandboxApproval.scenario_id == scenario_id,
            )
        )
    ).scalar_one_or_none()
    if approval is None:
        raise NotFoundError("Sandbox approval request not found")

    if approval.status != "pending":
        raise ConflictError(f"Approval is already in '{approval.status}' state")

    now = datetime.now(UTC)
    expires_at = (
        approval.expires_at.replace(tzinfo=UTC)
        if approval.expires_at.tzinfo is None
        else approval.expires_at
    )
    if expires_at < now:
        approval.status = "expired"
        await session.flush()
        raise ConflictError("Approval request has expired")

    expected_hash = compute_scenario_plan_hash(
        workspace_id=workspace_id,
        scenario_id=scenario_id,
        duration_seconds=payload.duration_seconds,
    )
    if approval.plan_hash != payload.plan_hash or approval.plan_hash != expected_hash:
        raise ConflictError("Approval plan_hash mismatch; request must be re-approved")

    if not settings.allow_self_approval and approval.requested_by == approver_id:
        raise ForbiddenError("Self-approval is disabled (ALLOW_SELF_APPROVAL=false)")

    approval.status = "approved"
    approval.approved_by = approver_id
    await session.flush()

    await _executor_request(
        "POST",
        f"/scenarios/{scenario_id}/activate",
        json_body={
            "idempotency_key": f"act-{approval.id}",
            "approval_id": str(approval.id),
            "duration_seconds": payload.duration_seconds,
        },
    )

    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=approver_id,
        action="sandbox.activate_scenario",
        target_type="sandbox_scenario",
        target_id=scenario_id,
        metadata={"approval_id": str(approval.id), "plan_hash": approval.plan_hash},
    )
    return await get_sandbox_status()


async def reset_sandbox(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    actor_id: UUID,
) -> SandboxStatusOut:
    """Reset any active sandbox fault back to healthy baseline."""
    _require_sandbox_enabled()
    await _executor_request("POST", "/scenarios/reset")
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="sandbox.reset",
        target_type="sandbox",
        target_id="orders-api-sandbox",
    )
    return await get_sandbox_status()


async def start_sandbox_load_test(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    actor_id: UUID,
    payload: LoadTestStartIn,
) -> LoadTestRunOut:
    """Start a bounded load test via sandbox-executor."""
    _require_sandbox_enabled()
    data = await _executor_request("POST", "/load-tests", json_body=payload.model_dump())
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="sandbox.start_load_test",
        target_type="load_test",
        target_id=str(data["run_id"]),
        metadata={"target": payload.target, "duration_seconds": payload.duration_seconds},
    )
    return LoadTestRunOut(**data)


async def get_sandbox_load_test(run_id: str) -> LoadTestRunOut:
    """Get load test status and metrics."""
    _require_sandbox_enabled()
    data = await _executor_request("GET", f"/load-tests/{run_id}")
    return LoadTestRunOut(**data)


async def cancel_sandbox_load_test(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    actor_id: UUID,
    run_id: str,
) -> LoadTestRunOut:
    """Cancel a running load test."""
    _require_sandbox_enabled()
    data = await _executor_request("POST", f"/load-tests/{run_id}/cancel")
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="sandbox.cancel_load_test",
        target_type="load_test",
        target_id=run_id,
    )
    return LoadTestRunOut(**data)
