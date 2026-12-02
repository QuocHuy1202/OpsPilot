"""Central Supervisor Agent planning and assessment logic."""

import time
from typing import Any

from opentelemetry import trace

from app.agent.budget import BudgetManager
from app.agent.context_builder import build_supervisor_context
from app.agent.contracts import SupervisorDecision
from app.agent.llm import LLMGateway
from app.agent.model_runtime import call_supervisor_model
from app.agent.registry import get_agent_registry
from app.agent.state import InvestigationState
from app.observability.metrics import AGENT_DURATION_SECONDS, AGENT_INVOCATIONS_TOTAL

_TRACER = trace.get_tracer("opspilot.agent.supervisor")


async def run_supervisor_step(
    *,
    state: InvestigationState,
    budget: BudgetManager,
    mode: str = "deterministic_test",
    gateway: LLMGateway | None = None,
) -> tuple[SupervisorDecision, dict[str, Any]]:
    """Run one Supervisor planning or assessment turn within global budget."""
    t0 = time.perf_counter()
    AGENT_INVOCATIONS_TOTAL.labels(agent_id="supervisor").inc()

    if state.get("cancellation_requested"):
        return (
            SupervisorDecision(
                decision="STOP_CANCELLED",
                rationale="Cancellation requested by caller",
                summary="Investigation cancelled; partial findings preserved.",
            ),
            {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "llm_calls": 0},
        )

    if budget.is_exhausted() or budget.supervisor_rounds >= budget.max_supervisor_rounds:
        return (
            SupervisorDecision(
                decision="STOP_BUDGET_EXCEEDED",
                rationale="Global execution budget or supervisor round limit reached",
                summary="Investigation stopped due to budget limits; partial findings preserved.",
            ),
            {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "llm_calls": 0},
        )

    if not await budget.reserve_llm_call():
        return (
            SupervisorDecision(
                decision="STOP_BUDGET_EXCEEDED",
                rationale="LLM call budget exhausted",
                summary="Investigation stopped due to LLM budget limits.",
            ),
            {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "llm_calls": 0},
        )

    agent = get_agent_registry().resolve("supervisor")
    ctx = build_supervisor_context(state)
    with _TRACER.start_as_current_span("agent.supervisor"):
        decision, usage = await call_supervisor_model(
            agent=agent,
            context=ctx,
            mode=mode,
            gateway=gateway,
        )
        await budget.reconcile_llm_call(
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
            cost_usd=usage["cost_usd"],
            cost_known=usage["cost_known"],
        )
        budget.supervisor_rounds += 1

    AGENT_DURATION_SECONDS.labels(agent_id="supervisor").observe(time.perf_counter() - t0)
    return decision, usage
