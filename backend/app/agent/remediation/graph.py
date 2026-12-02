"""LangGraph interrupt/resume subgraph for approval-gated Phase 6 Remediation."""

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agent.remediation.contracts import ApprovalRequest, ExecutionPlan


class RemediationWorkflowState(TypedDict, total=False):
    """Checkpointed state for approval-gated remediation execution."""

    workspace_id: str
    investigation_id: str
    plan: dict[str, Any]
    approval: dict[str, Any]
    approval_granted: bool
    execution_result: dict[str, Any]
    error_message: str


async def wait_for_approval_node(state: RemediationWorkflowState) -> dict[str, Any]:
    """Persist graph state and pause via LangGraph interrupt until human approval is recorded."""
    plan = ExecutionPlan.model_validate(state["plan"])
    approval_payload = interrupt(
        {
            "event": "remediation.approval.required",
            "plan_id": plan.plan_id,
            "plan_version": plan.plan_version,
            "plan_hash": plan.plan_hash,
            "risk_level": plan.risk_assessment.risk_level,
        }
    )
    if not isinstance(approval_payload, dict) or not approval_payload.get("approved"):
        return {"approval_granted": False, "error_message": "Approval not granted"}
    # Verify resume payload matches the exact plan_hash
    if approval_payload.get("plan_hash") != plan.plan_hash:
        return {"approval_granted": False, "error_message": "Plan hash mismatch on resume"}
    return {"approval_granted": True, "approval": approval_payload.get("approval") or {}}


async def execute_remediation_node(state: RemediationWorkflowState) -> dict[str, Any]:
    """Execute only if approval was verified from trusted storage."""
    if not state.get("approval_granted"):
        return {
            "execution_result": {
                "status": "CANCELLED",
                "error_message": state.get("error_message", "Approval not granted"),
            }
        }
    from app.agent.remediation.execution import execute_approved_plan

    plan = ExecutionPlan.model_validate(state["plan"])
    approval = ApprovalRequest.model_validate(state["approval"])
    result = await execute_approved_plan(plan=plan, approval=approval)
    return {"execution_result": result.model_dump(mode="json")}


def build_remediation_graph(*, checkpointer: Any = None) -> Any:
    """Compile the checkpointed approval-interrupt Remediation LangGraph."""
    builder = StateGraph(RemediationWorkflowState)
    builder.add_node("wait_for_approval", wait_for_approval_node)
    builder.add_node("execute_remediation", execute_remediation_node)
    builder.add_edge(START, "wait_for_approval")
    builder.add_edge("wait_for_approval", "execute_remediation")
    builder.add_edge("execute_remediation", END)
    return builder.compile(checkpointer=checkpointer)
