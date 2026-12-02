"""Workspace-scoped Phase 6 Remediation & Human Approval REST APIs."""

from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.remediation.action_registry import get_remediation_action_registry
from app.agent.remediation.contracts import (
    ApprovalRequest,
    ExecutionPlan,
    ExecutionResult,
    RemediationCandidate,
    RemediationEligibilityResult,
    RemediationReport,
    VerificationHandoff,
)
from app.agent.remediation.execution import execute_approved_plan
from app.agent.remediation.planning import build_execution_plan
from app.agent.remediation.preflight import run_preflight_checks
from app.agent.remediation.rollback import execute_rollback
from app.agent.remediation.validation import validate_remediation_plan_deterministically
from app.agent.workers.remediation_agent import run_remediation_planning
from app.core.config import get_settings
from app.core.deps import require_workspace_role
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.redaction import redact_dict
from app.db.models import (
    Investigation,
    InvestigationEvent,
    RCAReportRecord,
    RCAReviewRecord,
    RemediationApprovalRecord,
    RemediationExecutionRecord,
    RemediationPlanRecord,
    WorkspaceMember,
)
from app.db.session import get_db_session
from app.observability.metrics import (
    REMEDIATION_APPROVALS_TOTAL,
    REMEDIATION_EXECUTIONS_TOTAL,
    REMEDIATION_PLANS_TOTAL,
    REMEDIATION_ROLLBACKS_TOTAL,
)
from app.services.observability_service import record_audit_log

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["remediation"])


class ApprovalDecisionIn(BaseModel):
    """Approve, reject, or revoke a remediation approval request."""

    reason: str = Field(default="", max_length=500)


class SelectCandidateIn(BaseModel):
    """Select an alternative eligible candidate, creating a new plan version."""

    candidate_id: str = Field(min_length=3, max_length=64)


async def _emit_inv_event(
    session: AsyncSession,
    workspace_id: UUID,
    investigation_id: UUID,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    max_seq = (
        await session.execute(
            select(func.max(InvestigationEvent.sequence)).where(
                InvestigationEvent.investigation_id == investigation_id
            )
        )
    ).scalar_one()
    session.add(
        InvestigationEvent(
            investigation_id=investigation_id,
            workspace_id=workspace_id,
            sequence=int(max_seq or 0) + 1,
            event_type=event_type,
            payload=redact_dict(payload),
        )
    )
    await session.flush()


async def _get_scoped_plan(
    session: AsyncSession, workspace_id: UUID, plan_id: str
) -> RemediationPlanRecord:
    row = (
        await session.execute(
            select(RemediationPlanRecord).where(
                RemediationPlanRecord.plan_id == plan_id,
                RemediationPlanRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Remediation plan not found in this workspace")
    return row


@router.get("/remediation/actions", response_model=list[dict[str, Any]])
async def list_remediation_actions(
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
) -> list[dict[str, Any]]:
    """List allowlisted Phase 6 remediation actions and availability status."""
    return [a.model_dump(mode="json") for a in get_remediation_action_registry().list_actions()]


@router.post(
    "/investigations/{investigation_id}/remediation",
    response_model=dict[str, Any],
    status_code=status.HTTP_201_CREATED,
)
async def create_remediation_plan(
    workspace_id: UUID,
    investigation_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Evaluate RCA eligibility, generate candidates, and build an immutable execution plan."""
    inv = (
        await session.execute(
            select(Investigation).where(
                Investigation.id == investigation_id,
                Investigation.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if inv is None:
        raise NotFoundError("Investigation not found in this workspace")

    rca_row = (
        (
            await session.execute(
                select(RCAReportRecord)
                .where(
                    RCAReportRecord.investigation_id == investigation_id,
                    RCAReportRecord.workspace_id == workspace_id,
                )
                .order_by(RCAReportRecord.report_version.desc(), RCAReportRecord.created_at.desc())
            )
        )
        .scalars()
        .first()
    )
    if rca_row is None:
        raise ConflictError("No RCA report exists for this investigation yet")

    review_row = (
        (
            await session.execute(
                select(RCAReviewRecord)
                .where(
                    RCAReviewRecord.investigation_id == investigation_id,
                    RCAReviewRecord.workspace_id == workspace_id,
                )
                .order_by(RCAReviewRecord.created_at.desc())
            )
        )
        .scalars()
        .first()
    )

    existing_plans = (
        (
            await session.execute(
                select(RemediationPlanRecord).where(
                    RemediationPlanRecord.investigation_id == investigation_id,
                    RemediationPlanRecord.workspace_id == workspace_id,
                )
            )
        )
        .scalars()
        .all()
    )
    next_ver = len(existing_plans) + 1
    cfg = get_settings()

    eligibility, candidates, _selected, plan, critic_review = await run_remediation_planning(
        workspace_id=str(workspace_id),
        investigation_id=str(investigation_id),
        incident_id=str(inv.incident_id),
        rca_report=rca_row.report_json,
        rca_review=review_row.review_json if review_row else None,
        requested_by=str(member.user_id),
        plan_version=next_ver,
        ttl_seconds=cfg.remediation_approval_ttl_seconds,
    )
    REMEDIATION_PLANS_TOTAL.labels(eligibility=eligibility.status).inc()

    await _emit_inv_event(
        session,
        workspace_id,
        investigation_id,
        "remediation.eligibility.checked",
        {"status": eligibility.status, "blocking_reasons": eligibility.blocking_reasons},
    )

    if plan is None:
        return {
            "eligibility": eligibility.model_dump(mode="json"),
            "candidates": [c.model_dump(mode="json") for c in candidates],
            "plan": None,
            "critic_review": None,
        }

    plan_rec = RemediationPlanRecord(
        plan_id=plan.plan_id,
        plan_version=plan.plan_version,
        workspace_id=workspace_id,
        investigation_id=investigation_id,
        incident_id=inv.incident_id,
        rca_report_id=plan.rca_report_id,
        plan_hash=plan.plan_hash,
        risk_level=plan.risk_assessment.risk_level,
        status=plan.status,
        target_resources=plan.target_resources,
        eligibility_json=eligibility.model_dump(mode="json"),
        candidates_json=[c.model_dump(mode="json") for c in candidates],
        plan_json=plan.model_dump(mode="json"),
        critic_review_json=critic_review.model_dump(mode="json") if critic_review else {},
        created_by=member.user_id,
        expires_at=plan.expires_at,
    )
    session.add(plan_rec)
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="remediation.plan.created",
        target_type="remediation_plan",
        target_id=plan.plan_id,
        metadata={"plan_version": plan.plan_version, "plan_hash": plan.plan_hash},
    )
    await _emit_inv_event(
        session,
        workspace_id,
        investigation_id,
        "remediation.plan.created",
        {"plan_id": plan.plan_id, "plan_version": plan.plan_version},
    )
    await session.commit()
    return {
        "eligibility": eligibility.model_dump(mode="json"),
        "candidates": [c.model_dump(mode="json") for c in candidates],
        "plan": plan.model_dump(mode="json"),
        "critic_review": critic_review.model_dump(mode="json") if critic_review else None,
    }


@router.get("/investigations/{investigation_id}/remediation", response_model=dict[str, Any])
async def get_investigation_remediation(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return latest remediation plan, eligibility, approvals, and executions."""
    inv = (
        await session.execute(
            select(Investigation).where(
                Investigation.id == investigation_id,
                Investigation.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if inv is None:
        raise NotFoundError("Investigation not found in this workspace")

    plan_row = (
        (
            await session.execute(
                select(RemediationPlanRecord)
                .where(
                    RemediationPlanRecord.investigation_id == investigation_id,
                    RemediationPlanRecord.workspace_id == workspace_id,
                )
                .order_by(RemediationPlanRecord.plan_version.desc())
            )
        )
        .scalars()
        .first()
    )

    approvals = (
        (
            await session.execute(
                select(RemediationApprovalRecord)
                .where(
                    RemediationApprovalRecord.investigation_id == investigation_id,
                    RemediationApprovalRecord.workspace_id == workspace_id,
                )
                .order_by(RemediationApprovalRecord.created_at.desc())
            )
        )
        .scalars()
        .all()
    )

    executions = (
        (
            await session.execute(
                select(RemediationExecutionRecord)
                .where(
                    RemediationExecutionRecord.investigation_id == investigation_id,
                    RemediationExecutionRecord.workspace_id == workspace_id,
                )
                .order_by(RemediationExecutionRecord.created_at.desc())
            )
        )
        .scalars()
        .all()
    )

    return {
        "investigation_id": str(investigation_id),
        "has_plan": plan_row is not None,
        "eligibility": plan_row.eligibility_json if plan_row else None,
        "candidates": plan_row.candidates_json if plan_row else [],
        "latest_plan": plan_row.plan_json if plan_row else None,
        "critic_review": plan_row.critic_review_json if plan_row else None,
        "approvals": [
            {
                "approval_id": a.approval_id,
                "plan_id": a.plan_id,
                "plan_version": a.plan_version,
                "plan_hash": a.plan_hash,
                "risk_level": a.risk_level,
                "status": a.status,
                "requested_by": str(a.requested_by),
                "decided_by": str(a.decided_by) if a.decided_by else None,
                "decision_reason": a.decision_reason,
                "expires_at": a.expires_at.isoformat(),
                "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            }
            for a in approvals
        ],
        "executions": [e.execution_json for e in executions],
        "latest_report": executions[0].report_json if executions else None,
    }


@router.get("/remediation/plans/{plan_id}", response_model=dict[str, Any])
async def get_remediation_plan(
    workspace_id: UUID,
    plan_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return a specific immutable remediation plan."""
    row = await _get_scoped_plan(session, workspace_id, plan_id)
    return dict(row.plan_json)


@router.post("/remediation/plans/{plan_id}/select-candidate", response_model=dict[str, Any])
async def select_remediation_candidate(
    workspace_id: UUID,
    plan_id: str,
    payload: SelectCandidateIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Select an alternative candidate, creating a new plan version and invalidating old approvals."""
    old_row = await _get_scoped_plan(session, workspace_id, plan_id)
    candidates = [RemediationCandidate.model_validate(c) for c in old_row.candidates_json]
    chosen = next((c for c in candidates if c.candidate_id == payload.candidate_id), None)
    if chosen is None or chosen.strategy_type != "EXECUTABLE_ACTION" or not chosen.available:
        raise ConflictError("Selected candidate is not an available executable action")

    rca_row = (
        await session.execute(
            select(RCAReportRecord).where(RCAReportRecord.report_id == old_row.rca_report_id)
        )
    ).scalar_one()
    eligibility = RemediationEligibilityResult.model_validate(old_row.eligibility_json)
    cfg = get_settings()
    new_plan = build_execution_plan(
        workspace_id=str(workspace_id),
        investigation_id=str(old_row.investigation_id),
        incident_id=str(old_row.incident_id),
        rca_report=rca_row.report_json,
        candidate=chosen,
        created_by=str(member.user_id),
        plan_version=old_row.plan_version + 1,
        ttl_seconds=cfg.remediation_approval_ttl_seconds,
    )
    review = validate_remediation_plan_deterministically(
        plan=new_plan, eligibility=eligibility, rca_report=rca_row.report_json
    )

    # Invalidate prior pending/approved approvals for old plan
    await session.execute(
        update(RemediationApprovalRecord)
        .where(
            RemediationApprovalRecord.plan_id == old_row.plan_id,
            RemediationApprovalRecord.status.in_(["PENDING", "APPROVED"]),
        )
        .values(status="INVALIDATED")
    )
    old_row.status = "INVALIDATED"
    session.add(
        RemediationPlanRecord(
            plan_id=new_plan.plan_id,
            plan_version=new_plan.plan_version,
            workspace_id=workspace_id,
            investigation_id=old_row.investigation_id,
            incident_id=old_row.incident_id,
            rca_report_id=new_plan.rca_report_id,
            plan_hash=new_plan.plan_hash,
            risk_level=new_plan.risk_assessment.risk_level,
            status=new_plan.status,
            target_resources=new_plan.target_resources,
            eligibility_json=old_row.eligibility_json,
            candidates_json=old_row.candidates_json,
            plan_json=new_plan.model_dump(mode="json"),
            critic_review_json=review.model_dump(mode="json"),
            created_by=member.user_id,
            expires_at=new_plan.expires_at,
        )
    )
    await session.commit()
    return new_plan.model_dump(mode="json")


@router.post("/remediation/plans/{plan_id}/preflight", response_model=dict[str, Any])
async def preflight_remediation_plan(
    workspace_id: UUID,
    plan_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Run deterministic preflight checks for a remediation plan."""
    row = await _get_scoped_plan(session, workspace_id, plan_id)
    plan = ExecutionPlan.model_validate(row.plan_json)
    eligibility = RemediationEligibilityResult.model_validate(row.eligibility_json)
    res = await run_preflight_checks(
        plan=plan, eligibility=eligibility, workspace_id=str(workspace_id), probe_sandbox=True
    )
    return res.model_dump(mode="json")


@router.post(
    "/remediation/plans/{plan_id}/request-approval",
    response_model=dict[str, Any],
    status_code=status.HTTP_201_CREATED,
)
async def request_remediation_approval(
    workspace_id: UUID,
    plan_id: str,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Run preflight checks and submit an immutable approval request bound to plan_hash."""
    row = await _get_scoped_plan(session, workspace_id, plan_id)
    if row.status in ("INVALIDATED", "EXPIRED", "CANCELLED"):
        raise ConflictError(f"Cannot request approval for plan in status '{row.status}'")
    plan = ExecutionPlan.model_validate(row.plan_json)
    eligibility = RemediationEligibilityResult.model_validate(row.eligibility_json)
    preflight = await run_preflight_checks(
        plan=plan, eligibility=eligibility, workspace_id=str(workspace_id), probe_sandbox=False
    )
    if not preflight.passed:
        raise ConflictError(f"Preflight failed: {'; '.join(preflight.failures)}")

    approval = ApprovalRequest(
        approval_id=f"apr_{uuid4().hex[:12]}",
        workspace_id=str(workspace_id),
        investigation_id=str(row.investigation_id),
        plan_id=plan.plan_id,
        plan_version=plan.plan_version,
        plan_hash=plan.plan_hash,
        requested_actions=[s.action_id for s in plan.steps],
        target_resources=plan.target_resources,
        risk_level=plan.risk_assessment.risk_level,
        expected_impact=plan.expected_operational_impact,
        rollback_possible=plan.rollback_possible,
        requested_by=str(member.user_id),
        expires_at=plan.expires_at,
    )
    rec = RemediationApprovalRecord(
        approval_id=approval.approval_id,
        workspace_id=workspace_id,
        investigation_id=row.investigation_id,
        plan_id=plan.plan_id,
        plan_version=plan.plan_version,
        plan_hash=plan.plan_hash,
        risk_level=plan.risk_assessment.risk_level,
        status="PENDING",
        requested_by=member.user_id,
        expires_at=plan.expires_at,
    )
    row.status = "PENDING_APPROVAL"
    session.add(rec)
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="remediation.approval.requested",
        target_type="remediation_approval",
        target_id=approval.approval_id,
        metadata={"plan_id": plan.plan_id, "plan_hash": plan.plan_hash},
    )
    await _emit_inv_event(
        session,
        workspace_id,
        row.investigation_id,
        "remediation.approval.requested",
        {"approval_id": approval.approval_id, "plan_id": plan.plan_id},
    )
    await session.commit()
    return approval.model_dump(mode="json")


@router.post("/remediation/approvals/{approval_id}/approve", response_model=dict[str, Any])
async def approve_remediation(
    workspace_id: UUID,
    approval_id: str,
    payload: ApprovalDecisionIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Grant independent human approval (enforces ALLOW_SELF_APPROVAL=false)."""
    rec = (
        await session.execute(
            select(RemediationApprovalRecord).where(
                RemediationApprovalRecord.approval_id == approval_id,
                RemediationApprovalRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if rec is None:
        raise NotFoundError("Approval request not found in this workspace")

    settings = get_settings()
    if not settings.allow_self_approval and rec.requested_by == member.user_id:
        raise ForbiddenError("Self-approval is forbidden: requester cannot approve own plan")

    now = datetime.now(UTC)
    exp = (
        rec.expires_at.astimezone(UTC)
        if rec.expires_at.tzinfo
        else rec.expires_at.replace(tzinfo=UTC)
    )
    if now >= exp:
        rec.status = "EXPIRED"
        await session.commit()
        REMEDIATION_APPROVALS_TOTAL.labels(status="EXPIRED").inc()
        raise ConflictError("Approval request has expired")

    if rec.status != "PENDING":
        raise ConflictError(f"Cannot approve request in status '{rec.status}'")

    plan_row = await _get_scoped_plan(session, workspace_id, rec.plan_id)
    if plan_row.plan_hash != rec.plan_hash:
        rec.status = "INVALIDATED"
        await session.commit()
        raise ConflictError("Plan hash mismatch; approval invalidated")

    rec.status = "APPROVED"
    rec.decided_by = member.user_id
    rec.decision_reason = payload.reason
    rec.decided_at = now
    plan_row.status = "APPROVED"

    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="remediation.approval.granted",
        target_type="remediation_approval",
        target_id=rec.approval_id,
        metadata={"plan_id": rec.plan_id, "plan_hash": rec.plan_hash},
    )
    await _emit_inv_event(
        session,
        workspace_id,
        rec.investigation_id,
        "remediation.approval.granted",
        {"approval_id": rec.approval_id, "plan_id": rec.plan_id},
    )
    await session.commit()
    REMEDIATION_APPROVALS_TOTAL.labels(status="APPROVED").inc()
    return {"approval_id": rec.approval_id, "status": rec.status, "plan_id": rec.plan_id}


@router.post("/remediation/approvals/{approval_id}/reject", response_model=dict[str, Any])
async def reject_remediation(
    workspace_id: UUID,
    approval_id: str,
    payload: ApprovalDecisionIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Reject a pending remediation approval request."""
    rec = (
        await session.execute(
            select(RemediationApprovalRecord).where(
                RemediationApprovalRecord.approval_id == approval_id,
                RemediationApprovalRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if rec is None:
        raise NotFoundError("Approval request not found in this workspace")
    if rec.status != "PENDING":
        raise ConflictError(f"Cannot reject request in status '{rec.status}'")

    rec.status = "REJECTED"
    rec.decided_by = member.user_id
    rec.decision_reason = payload.reason
    rec.decided_at = datetime.now(UTC)
    plan_row = await _get_scoped_plan(session, workspace_id, rec.plan_id)
    plan_row.status = "REJECTED"
    await _emit_inv_event(
        session,
        workspace_id,
        rec.investigation_id,
        "remediation.approval.rejected",
        {"approval_id": rec.approval_id, "plan_id": rec.plan_id},
    )
    await session.commit()
    REMEDIATION_APPROVALS_TOTAL.labels(status="REJECTED").inc()
    return {"approval_id": rec.approval_id, "status": rec.status}


@router.post("/remediation/approvals/{approval_id}/revoke", response_model=dict[str, Any])
async def revoke_remediation(
    workspace_id: UUID,
    approval_id: str,
    payload: ApprovalDecisionIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Revoke a previously granted approval before execution."""
    rec = (
        await session.execute(
            select(RemediationApprovalRecord).where(
                RemediationApprovalRecord.approval_id == approval_id,
                RemediationApprovalRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if rec is None:
        raise NotFoundError("Approval request not found in this workspace")
    if rec.status not in ("PENDING", "APPROVED"):
        raise ConflictError(f"Cannot revoke request in status '{rec.status}'")

    rec.status = "REVOKED"
    rec.decided_by = member.user_id
    rec.decision_reason = payload.reason or "Revoked by operator"
    rec.decided_at = datetime.now(UTC)
    await session.commit()
    REMEDIATION_APPROVALS_TOTAL.labels(status="REVOKED").inc()
    return {"approval_id": rec.approval_id, "status": rec.status}


@router.post("/remediation/plans/{plan_id}/execute", response_model=dict[str, Any])
async def execute_remediation_plan(
    workspace_id: UUID,
    plan_id: str,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Atomically claim a valid approval, run preflight, and execute the approved plan."""
    plan_row = await _get_scoped_plan(session, workspace_id, plan_id)
    plan = ExecutionPlan.model_validate(plan_row.plan_json)
    eligibility = RemediationEligibilityResult.model_validate(plan_row.eligibility_json)

    # Prevent concurrent duplicate execution on the same target resource
    target_res = plan.target_resources[0] if plan.target_resources else "unknown"
    active_exec = (
        await session.execute(
            select(RemediationExecutionRecord).where(
                RemediationExecutionRecord.workspace_id == workspace_id,
                RemediationExecutionRecord.target_resource == target_res,
                RemediationExecutionRecord.status.in_(["QUEUED", "PREFLIGHT", "EXECUTING"]),
            )
        )
    ).scalar_one_or_none()
    if active_exec is not None:
        raise ConflictError(f"Another execution is already active on '{target_res}'")

    # Atomic single-use approval claim (APPROVED -> CONSUMED)
    now = datetime.now(UTC)
    apr_row = (
        (
            await session.execute(
                select(RemediationApprovalRecord)
                .where(
                    RemediationApprovalRecord.plan_id == plan_id,
                    RemediationApprovalRecord.workspace_id == workspace_id,
                    RemediationApprovalRecord.plan_hash == plan_row.plan_hash,
                    RemediationApprovalRecord.status == "APPROVED",
                )
                .order_by(RemediationApprovalRecord.created_at.desc())
            )
        )
        .scalars()
        .first()
    )
    if apr_row is None:
        raise ForbiddenError("No valid APPROVED request matches this exact plan and hash")

    exp = (
        apr_row.expires_at.astimezone(UTC)
        if apr_row.expires_at.tzinfo
        else apr_row.expires_at.replace(tzinfo=UTC)
    )
    if now >= exp:
        apr_row.status = "EXPIRED"
        await session.commit()
        raise ConflictError("Approval has expired")

    claim = await session.execute(
        update(RemediationApprovalRecord)
        .where(
            RemediationApprovalRecord.id == apr_row.id,
            RemediationApprovalRecord.status == "APPROVED",
        )
        .values(status="CONSUMED")
    )
    if claim.rowcount == 0:  # type: ignore[attr-defined]
        raise ConflictError("Approval was already consumed or revoked concurrently")

    preflight = await run_preflight_checks(
        plan=plan, eligibility=eligibility, workspace_id=str(workspace_id), probe_sandbox=True
    )
    if not preflight.passed:
        await session.commit()
        raise ConflictError(f"Preflight failed before execution: {'; '.join(preflight.failures)}")

    approval_model = ApprovalRequest(
        approval_id=apr_row.approval_id,
        workspace_id=str(workspace_id),
        investigation_id=str(plan_row.investigation_id),
        plan_id=plan.plan_id,
        plan_version=plan.plan_version,
        plan_hash=plan.plan_hash,
        requested_actions=[s.action_id for s in plan.steps],
        target_resources=plan.target_resources,
        risk_level=plan.risk_assessment.risk_level,
        expected_impact=plan.expected_operational_impact,
        rollback_possible=plan.rollback_possible,
        requested_by=str(apr_row.requested_by),
        expires_at=apr_row.expires_at,
        status="CONSUMED",
    )

    exec_id = f"exec_{uuid4().hex[:12]}"
    await _emit_inv_event(
        session,
        workspace_id,
        plan_row.investigation_id,
        "remediation.execution.started",
        {"execution_id": exec_id, "plan_id": plan.plan_id},
    )

    exec_result = await execute_approved_plan(
        plan=plan, approval=approval_model, execution_id=exec_id
    )
    REMEDIATION_EXECUTIONS_TOTAL.labels(status=exec_result.status).inc()

    handoff = VerificationHandoff(
        investigation_id=str(plan_row.investigation_id),
        incident_id=str(plan_row.incident_id),
        rca_report_id=plan_row.rca_report_id,
        plan_id=plan.plan_id,
        execution_id=exec_result.execution_id,
        execution_status=exec_result.status,
        target_resources=plan.target_resources,
        post_check_outcome=(
            exec_result.post_check.outcome if exec_result.post_check else "VERIFICATION_REQUIRED"
        ),
    )
    report = RemediationReport(
        report_id=f"remrep_{uuid4().hex[:12]}",
        investigation_id=str(plan_row.investigation_id),
        incident_id=str(plan_row.incident_id),
        rca_report_id=plan_row.rca_report_id,
        eligibility=eligibility,
        plan=plan,
        approval_status="CONSUMED",
        execution=exec_result,
        verification_handoff=handoff,
        limitations=plan.rollback_limitations,
    )

    session.add(
        RemediationExecutionRecord(
            execution_id=exec_result.execution_id,
            workspace_id=workspace_id,
            investigation_id=plan_row.investigation_id,
            plan_id=plan.plan_id,
            plan_hash=plan.plan_hash,
            approval_id=apr_row.approval_id,
            idempotency_key=f"{exec_id}_{plan.plan_hash[:12]}",
            status=exec_result.status,
            target_resource=target_res,
            execution_json=exec_result.model_dump(mode="json"),
            report_json=report.model_dump(mode="json"),
            executed_by=member.user_id,
        )
    )
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action=f"remediation.execution.{exec_result.status.lower()}",
        target_type="remediation_execution",
        target_id=exec_result.execution_id,
        metadata={"plan_id": plan.plan_id, "approval_id": apr_row.approval_id},
    )
    await _emit_inv_event(
        session,
        workspace_id,
        plan_row.investigation_id,
        "remediation.completed" if exec_result.status == "SUCCEEDED" else "remediation.failed",
        {"execution_id": exec_result.execution_id, "status": exec_result.status},
    )
    await session.commit()
    return report.model_dump(mode="json")


@router.get("/remediation/executions/{execution_id}", response_model=dict[str, Any])
async def get_remediation_execution(
    workspace_id: UUID,
    execution_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return execution receipt and step results."""
    row = (
        await session.execute(
            select(RemediationExecutionRecord).where(
                RemediationExecutionRecord.execution_id == execution_id,
                RemediationExecutionRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Remediation execution not found in this workspace")
    return dict(row.execution_json)


@router.get("/remediation/executions/{execution_id}/report", response_model=dict[str, Any])
async def get_remediation_report(
    workspace_id: UUID,
    execution_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return full RemediationReport and VerificationHandoff."""
    row = (
        await session.execute(
            select(RemediationExecutionRecord).where(
                RemediationExecutionRecord.execution_id == execution_id,
                RemediationExecutionRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Remediation execution not found in this workspace")
    return dict(row.report_json)


@router.post("/remediation/executions/{execution_id}/rollback", response_model=dict[str, Any])
async def rollback_remediation_execution(
    workspace_id: UUID,
    execution_id: str,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Execute allowlisted rollback steps for a completed/failed execution."""
    row = (
        await session.execute(
            select(RemediationExecutionRecord).where(
                RemediationExecutionRecord.execution_id == execution_id,
                RemediationExecutionRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Remediation execution not found in this workspace")

    plan_row = await _get_scoped_plan(session, workspace_id, row.plan_id)
    plan = ExecutionPlan.model_validate(plan_row.plan_json)
    exec_res = ExecutionResult.model_validate(row.execution_json)

    rb = await execute_rollback(plan=plan, execution=exec_res)
    REMEDIATION_ROLLBACKS_TOTAL.labels(status=rb.status).inc()

    exec_res.rollback_result = rb
    if rb.status == "ROLLED_BACK":
        exec_res.status = "ROLLED_BACK"
    elif rb.status == "ROLLBACK_FAILED":
        exec_res.status = "ROLLBACK_FAILED"
    row.status = exec_res.status
    row.execution_json = exec_res.model_dump(mode="json")

    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action=f"remediation.rollback.{rb.status.lower()}",
        target_type="remediation_execution",
        target_id=execution_id,
        metadata={"rollback_id": rb.rollback_id},
    )
    await session.commit()
    return rb.model_dump(mode="json")
