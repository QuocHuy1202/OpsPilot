"""Root Cause Analysis Agent worker implementing RootCauseAgentInterface."""

import time
from typing import Any
from uuid import UUID

from opentelemetry import trace

from app.agent.budget import BudgetManager
from app.agent.contracts import RootCauseAgentInterface
from app.agent.llm import LLMGateway
from app.agent.rca.contracts import (
    ConfidenceAssessment,
    Hypothesis,
    HypothesisRevision,
    RootCauseAnalysisRequest,
    RootCauseAnalysisResult,
)
from app.agent.rca.synthesis import run_rca_synthesis
from app.observability.metrics import AGENT_DURATION_SECONDS, AGENT_INVOCATIONS_TOTAL

_TRACER = trace.get_tracer("opspilot.agent.root_cause")


class RootCauseAgent(RootCauseAgentInterface):
    """Phase 5 Root Cause Agent implementing RootCauseAgentInterface."""

    def __init__(
        self,
        *,
        mode: str = "deterministic_test",
        gateway: LLMGateway | None = None,
        max_hypotheses: int = 6,
    ) -> None:
        self._mode = mode
        self._gateway = gateway
        self._max_hypotheses = max_hypotheses

    async def synthesize_root_cause(
        self,
        *,
        investigation_id: UUID,
        evidence_records: list[dict[str, Any]],
        candidate_explanations: list[str],
    ) -> dict[str, Any]:
        """Protocol method for formal root-cause synthesis."""
        req = RootCauseAnalysisRequest(
            investigation_id=investigation_id,
            incident_id=investigation_id,
            workspace_id=investigation_id,
            evidence_records=evidence_records,
            candidate_explanations=candidate_explanations,
            execution_mode=self._mode,
        )
        res = await run_rca_synthesis(
            request=req,
            gateway=self._gateway,
            max_hypotheses=self._max_hypotheses,
        )
        return res.model_dump(mode="json")


async def run_root_cause_agent(
    *,
    request: RootCauseAnalysisRequest,
    budget: BudgetManager,
    gateway: LLMGateway | None = None,
) -> RootCauseAnalysisResult:
    """Execute Root Cause Agent within global and RCA-specific budgets."""
    t0 = time.perf_counter()
    AGENT_INVOCATIONS_TOTAL.labels(agent_id="root_cause_agent").inc()

    if budget.is_exhausted() or budget.rca_rounds >= budget.max_rca_rounds:
        AGENT_DURATION_SECONDS.labels(agent_id="root_cause_agent").observe(time.perf_counter() - t0)
        return RootCauseAnalysisResult(
            rca_status="BUDGET_EXCEEDED",
            hypotheses=request.existing_hypotheses,
            hypothesis_revisions=request.existing_revisions,
            confidence_assessment=ConfidenceAssessment(
                confidence_level="INSUFFICIENT_EVIDENCE",
                limitations=["RCA round or global budget exhausted before synthesis."],
                rationale="Budget exhausted; partial hypotheses preserved.",
            ),
            warnings=["RCA budget exhausted"],
        )

    if budget.rca_llm_calls_used >= budget.max_rca_llm_calls or not await budget.reserve_llm_call():
        AGENT_DURATION_SECONDS.labels(agent_id="root_cause_agent").observe(time.perf_counter() - t0)
        return RootCauseAnalysisResult(
            rca_status="BUDGET_EXCEEDED",
            hypotheses=request.existing_hypotheses,
            hypothesis_revisions=request.existing_revisions,
            confidence_assessment=ConfidenceAssessment(
                confidence_level="INSUFFICIENT_EVIDENCE",
                limitations=["RCA LLM call budget exhausted."],
                rationale="LLM budget exhausted; partial hypotheses preserved.",
            ),
            warnings=["RCA LLM call budget exhausted"],
        )

    with _TRACER.start_as_current_span("agent.root_cause") as span:
        span.set_attribute("investigation.id", str(request.investigation_id))
        span.set_attribute("rca.iteration", request.rca_iteration)
        result = await run_rca_synthesis(
            request=request,
            gateway=gateway,
            max_hypotheses=budget.max_rca_hypotheses,
        )
        await budget.reconcile_llm_call(
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_usd=result.estimated_cost_usd,
            cost_known=result.cost_known,
        )
        budget.rca_rounds += 1
        budget.rca_llm_calls_used += result.llm_calls_used

    AGENT_DURATION_SECONDS.labels(agent_id="root_cause_agent").observe(time.perf_counter() - t0)
    return result


def parse_existing_hypotheses(raw: list[dict[str, Any]]) -> list[Hypothesis]:
    """Safely deserialize persisted hypothesis dicts from InvestigationState."""
    return [Hypothesis.model_validate(item) for item in raw]


def parse_existing_revisions(raw: list[dict[str, Any]]) -> list[HypothesisRevision]:
    """Safely deserialize persisted hypothesis revision dicts from InvestigationState."""
    return [HypothesisRevision.model_validate(item) for item in raw]
