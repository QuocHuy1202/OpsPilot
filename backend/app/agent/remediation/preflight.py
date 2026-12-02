"""Preflight validation before requesting human approval and immediately before execution."""

from datetime import UTC, datetime
from typing import Any

import httpx

from app.agent.remediation.action_registry import (
    UnknownRemediationActionError,
    get_remediation_action_registry,
)
from app.agent.remediation.contracts import (
    ExecutionPlan,
    PreflightResult,
    RemediationEligibilityResult,
)
from app.agent.remediation.planning import compute_plan_hash
from app.core.config import get_settings


async def run_preflight_checks(
    *,
    plan: ExecutionPlan,
    eligibility: RemediationEligibilityResult,
    workspace_id: str,
    probe_sandbox: bool = True,
) -> PreflightResult:
    """Validate plan integrity, hash, expiry, action availability, and live resource state."""
    checks: dict[str, bool] = {}
    failures: list[str] = []

    checks["workspace_match"] = plan.workspace_id == workspace_id
    if not checks["workspace_match"]:
        failures.append("Plan workspace_id does not match request workspace")

    checks["environment_sandbox"] = plan.target_environment == "sandbox"
    if not checks["environment_sandbox"]:
        failures.append("Only sandbox environment mutations are permitted")

    checks["rca_eligible"] = eligibility.status == "ELIGIBLE"
    if not checks["rca_eligible"]:
        failures.append(f"RCA eligibility is '{eligibility.status}' (must be ELIGIBLE)")

    expected_hash = compute_plan_hash(plan)
    checks["plan_hash_valid"] = plan.plan_hash == expected_hash
    if not checks["plan_hash_valid"]:
        failures.append("Plan hash mismatch: plan contents modified after hashing")

    now = datetime.now(UTC)
    exp = (
        plan.expires_at.astimezone(UTC)
        if plan.expires_at.tzinfo
        else plan.expires_at.replace(tzinfo=UTC)
    )
    checks["not_expired"] = now < exp
    if not checks["not_expired"]:
        failures.append("Execution plan has expired")

    checks["not_critical_risk"] = (
        plan.risk_assessment.risk_level != "CRITICAL" and not plan.risk_assessment.blocked_by_policy
    )
    if not checks["not_critical_risk"]:
        failures.append("Plan risk is CRITICAL or blocked by policy")

    reg = get_remediation_action_registry()
    actions_ok = bool(plan.steps)
    for step in plan.steps:
        try:
            act = reg.resolve(step.action_id)
            if not act.enabled:
                actions_ok = False
                failures.append(
                    f"Action '{step.action_id}' is disabled/blocked: {act.availability_reason}"
                )
        except UnknownRemediationActionError:
            actions_ok = False
            failures.append(f"Unknown remediation action: {step.action_id}")
    checks["actions_registered_and_enabled"] = actions_ok

    state_snapshot: dict[str, Any] = {}
    if probe_sandbox:
        cfg = get_settings()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                r = await client.get(
                    f"{cfg.sandbox_executor_url}/internal/remediation/state",
                    headers={"X-Sandbox-Token": cfg.internal_sandbox_token},
                )
                r.raise_for_status()
                state_snapshot = r.json()
                checks["executor_reachable"] = True
        except Exception as exc:
            checks["executor_reachable"] = False
            failures.append(f"Sandbox executor state probe failed: {type(exc).__name__}")
    else:
        checks["executor_reachable"] = True

    return PreflightResult(
        passed=all(checks.values()) and not failures,
        checks=checks,
        failures=failures,
        stale_plan_detected=not checks["not_expired"] or not checks["plan_hash_valid"],
        resource_state_snapshot=state_snapshot,
    )
