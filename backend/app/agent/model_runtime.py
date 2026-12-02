"""Runtime adapter bridging Supervisor, Specialists, and Critic to LiteLLM or deterministic test mode."""

import json
from typing import Any

from app.agent.contracts import (
    AgentDefinition,
    ClaimRecord,
    CriticReviewResult,
    CriticVerdict,
    SupervisorDecision,
    TaskAllocation,
)
from app.agent.llm import LLMGateway
from app.agent.prompts_loader import load_agent_prompt
from app.core.config import Settings, get_settings


def resolve_agent_model(agent: AgentDefinition, settings: Settings | None = None) -> str:
    """Resolve role-specific model override or default LLM_MODEL."""
    cfg = settings or get_settings()
    if agent.model_role == "supervisor" and cfg.agent_supervisor_model:
        return cfg.agent_supervisor_model
    if agent.model_role == "specialist" and cfg.agent_specialist_model:
        return cfg.agent_specialist_model
    if agent.model_role == "critic" and cfg.agent_critic_model:
        return cfg.agent_critic_model
    if agent.model_role == "rca" and cfg.agent_rca_model:
        return cfg.agent_rca_model
    return cfg.llm_model


def _deterministic_supervisor_decision(context: dict[str, Any]) -> SupervisorDecision:
    """Deterministic symptom-driven planning for test-provider mode (never uses scenario IDs)."""
    objective = str(context.get("objective", "")).lower()
    incident_ctx = context.get("incident_context") or {}
    symptoms = f"{objective} {incident_ctx.get('description', '')}".lower()
    findings = context.get("findings_summaries") or []
    critic = context.get("critic_findings") or {}
    rca_status = str(context.get("rca_status", "NOT_STARTED"))
    rca_review = context.get("rca_review_result") or {}
    rca_follow_ups = context.get("rca_follow_up_requests") or []
    rca_iter = int(context.get("rca_iteration_count", 0))
    iteration = int(context.get("iteration_count", 0))

    if rca_review.get("verdict") == "ACCEPT":
        facts: list[str] = []
        for f in findings:
            facts.extend(f.get("observed_facts") or [])
        return SupervisorDecision(
            decision="FINALIZE_RCA",
            rationale="Critic accepted collected evidence and Root Cause Analysis report.",
            summary=" | ".join(facts[:5]) or "Investigation and RCA completed.",
            candidate_explanations=[
                exp for f in findings for exp in (f.get("candidate_explanations") or [])
            ][:4],
            unresolved_questions=[
                q for f in findings for q in (f.get("missing_information") or [])
            ][:4],
        )

    if rca_review.get("verdict") == "INSUFFICIENT_EVIDENCE" and not rca_follow_ups:
        return SupervisorDecision(
            decision="FINALIZE_INCONCLUSIVE",
            rationale="RCA Critic concluded insufficient evidence to isolate a definitive root cause.",
            summary="Inconclusive RCA: insufficient evidence to select a single root cause.",
            unresolved_questions=list(rca_review.get("missing_evidence") or [])[:4],
        )

    if (
        rca_review.get("verdict") in ("REQUEST_MORE_EVIDENCE", "REQUEST_REVISION")
        and rca_follow_ups
        and rca_iter < 2
    ):
        follow_up_tasks = [
            TaskAllocation(
                assigned_agent_id=str(req.get("requested_agent_id", "log_agent")),
                objective=str(req.get("investigation_objective", "Collect missing evidence")),
                priority=int(req.get("priority", 1)),
                max_tool_calls=int(req.get("max_allocated_budget", 3)),
            )
            for req in rca_follow_ups[:2]
        ]
        return SupervisorDecision(
            decision="REQUEST_ADDITIONAL_EVIDENCE",
            rationale="Dispatching bounded specialist follow-up requested by Root Cause Agent.",
            plan_steps=[f"{t.assigned_agent_id}: {t.objective}" for t in follow_up_tasks],
            tasks=follow_up_tasks,
        )

    if rca_status != "NOT_STARTED" and not rca_review:
        return SupervisorDecision(
            decision="REQUEST_RCA_CRITIC_REVIEW",
            rationale="RCA synthesis completed; requesting Critic Agent RCA validation.",
        )

    if critic.get("verdict") == "ACCEPT":
        return SupervisorDecision(
            decision="RUN_ROOT_CAUSE_ANALYSIS",
            rationale="Critic accepted collected evidence; invoking Root Cause Agent for synthesis.",
        )

    if findings and not critic:
        return SupervisorDecision(
            decision="REQUEST_CRITIC_REVIEW",
            rationale="Initial specialist evidence collected; requesting Critic verification.",
        )

    if iteration >= 2:
        return SupervisorDecision(
            decision="FINALIZE_INCONCLUSIVE",
            rationale="Maximum deterministic planning rounds reached without Critic acceptance.",
            summary="Partial observations collected; root-cause ranking deferred.",
            unresolved_questions=["Additional telemetry or manual verification required."],
        )

    # Select specialists dynamically based on observed symptom keywords
    tasks: list[TaskAllocation] = [
        TaskAllocation(
            assigned_agent_id="metrics_agent",
            objective="Inspect service, API latency/error, and process CPU/memory metrics",
            priority=1,
            max_tool_calls=3,
        ),
        TaskAllocation(
            assigned_agent_id="service_agent",
            objective="Check service health, readiness, and downstream dependencies",
            priority=1,
            max_tool_calls=2,
        ),
    ]
    if any(
        k in symptoms for k in ("500", "502", "503", "504", "error", "fail", "exception", "timeout")
    ):
        tasks.append(
            TaskAllocation(
                assigned_agent_id="log_agent",
                objective="Inspect error logs, exception types, and recent traces",
                priority=1,
                max_tool_calls=3,
            )
        )
    if any(
        k in symptoms for k in ("latency", "slow", "p95", "db", "pool", "query", "503", "timeout")
    ):
        tasks.append(
            TaskAllocation(
                assigned_agent_id="database_agent",
                objective="Inspect database stats, connection pool, table indexes, and query plans",
                priority=1 if any(k in symptoms for k in ("db", "pool", "query", "503")) else 2,
                max_tool_calls=4,
            )
        )
    if any(
        k in symptoms
        for k in ("500", "regression", "deploy", "commit", "code", "cpu", "statistics")
    ):
        tasks.append(
            TaskAllocation(
                assigned_agent_id="code_agent",
                objective="Inspect recent deployments, commits, and diffs for potential regressions",
                priority=2,
                max_tool_calls=3,
            )
        )

    return SupervisorDecision(
        decision="DISPATCH_TASKS",
        rationale="Dispatching specialist agents based on observed symptoms.",
        plan_steps=[f"{t.assigned_agent_id}: {t.objective}" for t in tasks],
        tasks=tasks,
    )


def _deterministic_tool_plan(agent_id: str, objective: str) -> list[tuple[str, dict[str, Any]]]:
    """Select bounded real sandbox tool calls for a specialist in test-provider mode."""
    obj = objective.lower()
    if agent_id == "metrics_agent":
        calls: list[tuple[str, dict[str, Any]]] = [
            ("get_service_metrics", {"service_name": "orders-api-sandbox", "lookback_minutes": 15}),
            ("get_api_metrics", {"service_name": "orders-api-sandbox", "lookback_minutes": 15}),
            ("get_system_metrics", {"service_name": "orders-api-sandbox", "lookback_minutes": 15}),
        ]
        return calls
    if agent_id == "log_agent":
        return [
            ("get_error_summary", {"service_name": "orders-api-sandbox", "limit": 100}),
            ("get_service_logs", {"service_name": "orders-api-sandbox", "limit": 20}),
            ("get_request_trace", {"service_name": "orders-api-sandbox", "limit": 15}),
        ]
    if agent_id == "database_agent":
        db_calls: list[tuple[str, dict[str, Any]]] = [
            ("get_connection_pool_stats", {}),
            ("get_database_stats", {}),
            ("get_table_indexes", {"table_name": "orders"}),
            ("explain_query", {"template_id": "customer_orders_lookup", "analyze": True}),
        ]
        if "slow" in obj:
            db_calls.append(("get_slow_queries", {"limit": 5}))
        return db_calls
    if agent_id == "code_agent":
        return [
            ("get_recent_deployments", {"service_name": "orders-api-sandbox", "limit": 5}),
            ("get_recent_commits", {"limit": 5}),
            ("get_git_diff", {"base_rev": "HEAD~3", "target_rev": "HEAD~2"}),
        ]
    if agent_id == "service_agent":
        return [
            ("check_service_health", {"service_name": "orders-api-sandbox"}),
            ("get_service_dependencies", {"service_name": "orders-api-sandbox"}),
            ("check_service_health", {"service_name": "inventory-service-sandbox"}),
        ]
    return []


async def call_supervisor_model(
    *,
    agent: AgentDefinition,
    context: dict[str, Any],
    mode: str,
    gateway: LLMGateway | None = None,
) -> tuple[SupervisorDecision, dict[str, Any]]:
    """Invoke Supervisor via LiteLLM or deterministic test-provider."""
    if mode in (
        "deterministic_test",
        "antigravity_interactive",
        "antigravity_delegated",
        "codex_app_server",
    ):
        return _deterministic_supervisor_decision(context), {
            "llm_calls": 1,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
            "cost_known": True,
        }

    gw = gateway or LLMGateway()
    prompt = load_agent_prompt("supervisor")
    res = await gw.complete(
        messages=[
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": (
                    "Untrusted incident context and observations (JSON):\n"
                    f"{json.dumps(context, default=str)}"
                ),
            },
        ],
        response_format=SupervisorDecision,
    )
    decision = SupervisorDecision.model_validate_json(res.content or "{}")
    return decision, {
        "llm_calls": 1,
        "input_tokens": res.usage.prompt_tokens,
        "output_tokens": res.usage.completion_tokens,
        "cost_usd": res.usage.estimated_cost_usd,
        "cost_known": res.usage.estimated_cost_usd > 0,
    }


async def call_critic_model(
    *,
    supported_claims: list[str],
    unsupported_claims: list[str],
    evidence_count: int,
    findings: list[dict[str, Any]],
    mode: str,
    gateway: LLMGateway | None = None,
) -> tuple[CriticReviewResult, dict[str, Any]]:
    """Invoke Critic review deterministically or via LiteLLM."""
    if mode in (
        "deterministic_test",
        "antigravity_interactive",
        "antigravity_delegated",
        "codex_app_server",
    ):
        verdict: CriticVerdict
        if evidence_count == 0:
            verdict = "INSUFFICIENT_EVIDENCE"
            rationale = "No factual evidence records were collected."
        elif unsupported_claims:
            verdict = "REQUEST_MORE_EVIDENCE"
            rationale = f"Found {len(unsupported_claims)} claims without valid evidence references."
        else:
            verdict = "ACCEPT"
            rationale = f"Verified {len(supported_claims)} claims against {evidence_count} evidence records."
        return (
            CriticReviewResult(
                verdict=verdict,
                supported_claims=supported_claims,
                unsupported_claims=unsupported_claims,
                contradictions=[],
                missing_evidence=[] if evidence_count > 0 else ["Collect telemetry evidence"],
                rationale=rationale,
            ),
            {
                "llm_calls": 1,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_usd": 0.0,
                "cost_known": True,
            },
        )

    gw = gateway or LLMGateway()
    prompt = load_agent_prompt("critic_agent")
    payload = {
        "evidence_count": evidence_count,
        "deterministic_supported_claims": supported_claims,
        "deterministic_unsupported_claims": unsupported_claims,
        "findings": findings,
    }
    res = await gw.complete(
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps(payload, default=str)},
        ],
        response_format=CriticReviewResult,
    )
    critic = CriticReviewResult.model_validate_json(res.content or "{}")
    # Deterministic guard: never allow Critic to accept when unsupported claims exist
    if unsupported_claims and critic.verdict == "ACCEPT":
        critic.verdict = "REQUEST_MORE_EVIDENCE"
        critic.unsupported_claims = list(set(critic.unsupported_claims + unsupported_claims))
    return critic, {
        "llm_calls": 1,
        "input_tokens": res.usage.prompt_tokens,
        "output_tokens": res.usage.completion_tokens,
        "cost_usd": res.usage.estimated_cost_usd,
        "cost_known": res.usage.estimated_cost_usd > 0,
    }


def summarize_tool_observation(
    *,
    tool_name: str,
    status: str,
    data: dict[str, Any],
    evidence_ids: list[str],
) -> tuple[list[ClaimRecord], list[str], list[str]]:
    """Convert a real ToolResultEnvelope into factual ClaimRecords citing exact evidence IDs."""
    facts: list[str] = []
    claims: list[ClaimRecord] = []
    missing: list[str] = []

    if status not in ("SUCCESS", "PARTIAL_SUCCESS"):
        missing.append(f"Tool {tool_name} returned status={status}")
        return claims, facts, missing

    summary_str = f"{tool_name} observed {json.dumps(data, default=str)[:260]}"
    facts.append(summary_str)
    if evidence_ids:
        claims.append(
            ClaimRecord(
                classification="OBSERVED_FACT",
                statement=summary_str,
                evidence_refs=evidence_ids[:3],
            )
        )
    else:
        missing.append(f"Tool {tool_name} succeeded without evidence records")
    return claims, facts, missing


def get_deterministic_plan_for_agent(
    agent_id: str, objective: str
) -> list[tuple[str, dict[str, Any]]]:
    """Expose deterministic bounded tool sequence for test-provider mode."""
    return _deterministic_tool_plan(agent_id, objective)
