"""Allowlisted rollback execution using captured pre-execution state."""

from typing import Any
from uuid import uuid4

import httpx

from app.agent.remediation.contracts import (
    ExecutionPlan,
    ExecutionResult,
    RollbackResult,
)
from app.core.config import get_settings


async def execute_rollback(
    *,
    plan: ExecutionPlan,
    execution: ExecutionResult,
    executor_client: httpx.AsyncClient | None = None,
) -> RollbackResult:
    """Execute allowlisted rollback steps for an approved reversible plan."""
    rb_id = f"rb_{uuid4().hex[:12]}"
    if not plan.rollback_possible or not plan.rollback_steps:
        return RollbackResult(
            rollback_id=rb_id,
            execution_id=execution.execution_id,
            status="SKIPPED",
            details="Plan has no automated rollback steps; manual compensating action required.",
        )

    pre_by_step = {s.step_index: s.pre_state for s in execution.step_results}
    cfg = get_settings()
    own_client = executor_client is None
    client = executor_client or httpx.AsyncClient(base_url=cfg.sandbox_executor_url, timeout=30.0)
    results: list[dict[str, Any]] = []
    try:
        for rb in reversed(plan.rollback_steps):
            pre_state = pre_by_step.get(rb.step_index, {})
            idem_key = f"{rb_id}_step_{rb.step_index}"
            try:
                resp = await client.post(
                    "/internal/remediation/rollback",
                    headers={"X-Sandbox-Token": cfg.internal_sandbox_token},
                    json={
                        "action_id": rb.rollback_action_id,
                        "pre_state": pre_state,
                        "idempotency_key": idem_key,
                        "execution_id": execution.execution_id,
                    },
                    timeout=float(rb.timeout_seconds),
                )
                resp.raise_for_status()
                results.append(resp.json())
            except Exception as exc:
                results.append({"status": "ROLLBACK_FAILED", "error": type(exc).__name__})
                return RollbackResult(
                    rollback_id=rb_id,
                    execution_id=execution.execution_id,
                    status="ROLLBACK_FAILED",
                    steps=results,
                    details=f"Rollback failed: {type(exc).__name__}",
                )
    finally:
        if own_client:
            await client.aclose()

    return RollbackResult(
        rollback_id=rb_id,
        execution_id=execution.execution_id,
        status="ROLLED_BACK",
        steps=results,
        details="Rollback steps completed.",
    )
