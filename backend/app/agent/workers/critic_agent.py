"""Critic Agent reviewing evidence provenance, contradictions, and completeness."""

import time
from typing import Any

from opentelemetry import trace

from app.agent.budget import BudgetManager
from app.agent.contracts import CriticReviewResult
from app.agent.evidence import validate_evidence_references
from app.agent.llm import LLMGateway
from app.agent.model_runtime import call_critic_model
from app.agent.prompts_loader import load_agent_prompt
from app.agent.rca.contracts import RCAReviewResult, RootCauseAnalysisResult
from app.agent.rca.validation import validate_rca_deterministically
from app.observability.metrics import AGENT_DURATION_SECONDS, AGENT_INVOCATIONS_TOTAL

_TRACER = trace.get_tracer("opspilot.agent.critic")


async def run_critic_agent(
    *,
    findings: list[dict[str, Any]],
    evidence_records: list[dict[str, Any]],
    budget: BudgetManager,
    mode: str = "deterministic_test",
    gateway: LLMGateway | None = None,
) -> CriticReviewResult:
    """Validate evidence references deterministically and run Critic review."""
    t0 = time.perf_counter()
    AGENT_INVOCATIONS_TOTAL.labels(agent_id="critic_agent").inc()

    with _TRACER.start_as_current_span("agent.critic"):
        supported, unsupported = validate_evidence_references(
            findings=findings,
            evidence_records=evidence_records,
        )
        if not await budget.reserve_llm_call():
            AGENT_DURATION_SECONDS.labels(agent_id="critic_agent").observe(time.perf_counter() - t0)
            return CriticReviewResult(
                verdict="INSUFFICIENT_EVIDENCE",
                supported_claims=supported,
                unsupported_claims=unsupported,
                rationale="LLM budget exhausted before Critic review",
            )

        result, usage = await call_critic_model(
            supported_claims=supported,
            unsupported_claims=unsupported,
            evidence_count=len(evidence_records),
            findings=findings,
            mode=mode,
            gateway=gateway,
        )
        await budget.reconcile_llm_call(
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
            cost_usd=usage["cost_usd"],
            cost_known=usage["cost_known"],
        )

    AGENT_DURATION_SECONDS.labels(agent_id="critic_agent").observe(time.perf_counter() - t0)
    return result


async def run_rca_critic_review(
    *,
    rca_result: RootCauseAnalysisResult,
    evidence_records: list[dict[str, Any]],
    budget: BudgetManager,
    mode: str = "deterministic_test",
    gateway: LLMGateway | None = None,
) -> RCAReviewResult:
    """Validate RCA result deterministically and optionally augment with Critic LLM review."""
    t0 = time.perf_counter()
    AGENT_INVOCATIONS_TOTAL.labels(agent_id="critic_agent").inc()

    with _TRACER.start_as_current_span("agent.critic.rca"):
        det_review = validate_rca_deterministically(
            rca_result=rca_result,
            evidence_records=evidence_records,
        )
        if (
            mode
            in (
                "deterministic_test",
                "antigravity_interactive",
                "antigravity_delegated",
                "codex_app_server",
            )
            or det_review.verdict != "ACCEPT"
        ):
            AGENT_DURATION_SECONDS.labels(agent_id="critic_agent").observe(time.perf_counter() - t0)
            return det_review

        if not await budget.reserve_llm_call():
            AGENT_DURATION_SECONDS.labels(agent_id="critic_agent").observe(time.perf_counter() - t0)
            return det_review

        import json

        gw = gateway or LLMGateway()
        prompt = load_agent_prompt("critic_agent")
        res = await gw.complete(
            messages=[
                {"role": "system", "content": prompt},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "task": "Review RCA synthesis result",
                            "deterministic_checks": det_review.model_dump(mode="json"),
                            "rca_result": rca_result.model_dump(mode="json"),
                        },
                        default=str,
                    ),
                },
            ],
            response_format=RCAReviewResult,
        )
        llm_review = RCAReviewResult.model_validate_json(res.content or "{}")
        await budget.reconcile_llm_call(
            input_tokens=res.usage.prompt_tokens,
            output_tokens=res.usage.completion_tokens,
            cost_usd=res.usage.estimated_cost_usd,
            cost_known=res.usage.estimated_cost_usd > 0,
        )
        # Never allow LLM Critic to override deterministic rejection/insufficiency
        if det_review.verdict != "ACCEPT":
            llm_review.verdict = det_review.verdict
            llm_review.unsupported_claims = sorted(
                set(llm_review.unsupported_claims + det_review.unsupported_claims)
            )

    AGENT_DURATION_SECONDS.labels(agent_id="critic_agent").observe(time.perf_counter() - t0)
    return llm_review
