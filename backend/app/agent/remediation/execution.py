"""Trusted-boundary remediation execution, reconciliation, and post-execution checks."""

import time
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx

from app.agent.remediation.contracts import (
    ApprovalRequest,
    ExecutionPlan,
    ExecutionResult,
    ExecutionStepResult,
    PostCheckOutcome,
    PostExecutionCheck,
)
from app.agent.remediation.planning import compute_plan_hash
from app.core.config import get_settings


async def run_post_execution_checks(
    *,
    plan: ExecutionPlan,
    step_results: list[ExecutionStepResult],
) -> PostExecutionCheck:
    """Probe live sandbox resource state after execution without fabricating recovery."""
    if any(s.status != "SUCCEEDED" for s in step_results):
        return PostExecutionCheck(
            outcome="RECOVERY_NOT_CONFIRMED",
            postconditions_met=False,
            details="One or more execution steps did not succeed.",
        )

    cfg = get_settings()
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(
                f"{cfg.sandbox_executor_url}/internal/remediation/state",
                headers={"X-Sandbox-Token": cfg.internal_sandbox_token},
            )
            r.raise_for_status()
            state = r.json()
    except Exception as exc:
        return PostExecutionCheck(
            outcome="VERIFICATION_REQUIRED",
            postconditions_met=False,
            details=f"Could not probe post-execution state: {type(exc).__name__}",
        )

    met = True
    for step in plan.steps:
        if step.action_id == "restore_approved_index":
            met = met and bool(state.get("index_ix_orders_customer_id_created_at_valid"))
        elif step.action_id == "restore_sandbox_dependency":
            met = met and bool(state.get("inventory_service_healthy"))
        elif step.action_id in (
            "recover_sandbox_connection_pool",
            "restore_approved_application_implementation",
        ):
            met = met and bool(state.get("orders_api_ready"))

    outcome: PostCheckOutcome = "POSTCONDITIONS_MET" if met else "RECOVERY_NOT_CONFIRMED"
    return PostExecutionCheck(
        outcome=outcome,
        checks=state,
        postconditions_met=met,
        details=(
            "Action postconditions verified; Phase 7 sustained recovery verification required before closing incident."
            if met
            else "Action executed but target postconditions were not confirmed."
        ),
    )


async def execute_approved_plan(
    *,
    plan: ExecutionPlan,
    approval: ApprovalRequest,
    execution_id: str | None = None,
    executor_client: httpx.AsyncClient | None = None,
) -> ExecutionResult:
    """Execute an approved, hash-verified plan against the trusted sandbox-executor boundary."""
    exec_id = execution_id or f"exec_{uuid4().hex[:12]}"
    started = datetime.now(UTC)

    # Revalidate exact approval and plan hash at the execution boundary
    now = datetime.now(UTC)
    exp = (
        approval.expires_at.astimezone(UTC)
        if approval.expires_at.tzinfo
        else approval.expires_at.replace(tzinfo=UTC)
    )
    if approval.status not in ("APPROVED", "CONSUMED"):
        return ExecutionResult(
            execution_id=exec_id,
            plan_id=plan.plan_id,
            plan_version=plan.plan_version,
            plan_hash=plan.plan_hash,
            approval_id=approval.approval_id,
            status="FAILED",
            started_at=started,
            ended_at=datetime.now(UTC),
            error_message=f"Approval status '{approval.status}' is not authorized for execution",
        )
    if now >= exp:
        return ExecutionResult(
            execution_id=exec_id,
            plan_id=plan.plan_id,
            plan_version=plan.plan_version,
            plan_hash=plan.plan_hash,
            approval_id=approval.approval_id,
            status="FAILED",
            started_at=started,
            ended_at=datetime.now(UTC),
            error_message="Approval expired before execution",
        )
    if approval.plan_hash != plan.plan_hash or plan.plan_hash != compute_plan_hash(plan):
        return ExecutionResult(
            execution_id=exec_id,
            plan_id=plan.plan_id,
            plan_version=plan.plan_version,
            plan_hash=plan.plan_hash,
            approval_id=approval.approval_id,
            status="FAILED",
            started_at=started,
            ended_at=datetime.now(UTC),
            error_message="Plan hash mismatch at execution boundary",
        )

    cfg = get_settings()
    step_results: list[ExecutionStepResult] = []
    final_status = "SUCCEEDED"
    err_msg: str | None = None

    own_client = executor_client is None
    client = executor_client or httpx.AsyncClient(
        base_url=cfg.sandbox_executor_url, timeout=float(cfg.remediation_execution_timeout_seconds)
    )
    try:
        for step in plan.steps:
            idem_key = f"{exec_id}_step_{step.step_index}_{plan.plan_hash[:12]}"
            t0 = time.perf_counter()
            try:
                resp = await client.post(
                    "/internal/remediation/execute",
                    headers={"X-Sandbox-Token": cfg.internal_sandbox_token},
                    json={
                        "action_id": step.action_id,
                        "parameters": step.parameters,
                        "idempotency_key": idem_key,
                        "plan_id": plan.plan_id,
                        "plan_hash": plan.plan_hash,
                        "approval_id": approval.approval_id,
                    },
                    timeout=float(step.timeout_seconds),
                )
                resp.raise_for_status()
                body: dict[str, Any] = resp.json()
                step_results.append(
                    ExecutionStepResult(
                        step_index=step.step_index,
                        action_id=step.action_id,
                        status="SUCCEEDED",
                        idempotency_key=idem_key,
                        pre_state=dict(body.get("pre_state") or {}),
                        post_state=dict(body.get("post_state") or {}),
                        details=str(body.get("details", "")),
                        duration_ms=int((time.perf_counter() - t0) * 1000),
                    )
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                # Lost response or timeout after request sent -> UNKNOWN_OUTCOME (must reconcile)
                step_results.append(
                    ExecutionStepResult(
                        step_index=step.step_index,
                        action_id=step.action_id,
                        status="UNKNOWN_OUTCOME",
                        idempotency_key=idem_key,
                        details=f"Communication interrupted: {type(exc).__name__}",
                        duration_ms=int((time.perf_counter() - t0) * 1000),
                    )
                )
                final_status = "UNKNOWN_OUTCOME"
                err_msg = f"Step {step.step_index} outcome unknown; reconciliation required"
                break
            except Exception as exc:
                step_results.append(
                    ExecutionStepResult(
                        step_index=step.step_index,
                        action_id=step.action_id,
                        status="FAILED",
                        idempotency_key=idem_key,
                        details=f"Execution failed: {type(exc).__name__}: {str(exc)[:200]}",
                        duration_ms=int((time.perf_counter() - t0) * 1000),
                    )
                )
                final_status = "PARTIALLY_EXECUTED" if step.step_index > 1 else "FAILED"
                err_msg = f"Step {step.step_index} failed"
                break
    finally:
        if own_client:
            await client.aclose()

    post_check: PostExecutionCheck | None = None
    if final_status == "SUCCEEDED":
        post_check = await run_post_execution_checks(plan=plan, step_results=step_results)
        if not post_check.postconditions_met:
            final_status = "FAILED"
            err_msg = post_check.details

    return ExecutionResult(
        execution_id=exec_id,
        plan_id=plan.plan_id,
        plan_version=plan.plan_version,
        plan_hash=plan.plan_hash,
        approval_id=approval.approval_id,
        status=final_status,
        step_results=step_results,
        post_check=post_check,
        started_at=started,
        ended_at=datetime.now(UTC),
        error_message=err_msg,
    )
