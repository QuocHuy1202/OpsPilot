"""Adaptive symptom- and capability-aware specialist routing (never uses INC IDs)."""

from app.agent.optimization.contracts import (
    InvestigationComplexityAssessment,
    OptimizationPolicy,
    RoutingDecision,
)

ALL_SPECIALISTS = (
    "metrics_agent",
    "log_agent",
    "database_agent",
    "code_agent",
    "service_agent",
)


def compute_adaptive_routing(
    *,
    symptoms_text: str,
    complexity: InvestigationComplexityAssessment,
    policy: OptimizationPolicy,
    existing_evidence_categories: set[str] | None = None,
) -> tuple[list[RoutingDecision], list[str]]:
    """Select only relevant specialists with rationale, priority, and dependencies."""
    if not policy.adaptive_routing_enabled:
        baseline_decisions = [
            RoutingDecision(
                agent_id=aid,
                objective=f"Collect {aid.replace('_agent', '')} diagnostics for incident symptoms.",
                rationale="Baseline policy invokes all specialist roles.",
                expected_evidence=[aid.replace("_agent", "")],
                priority=idx + 1,
                selected=True,
            )
            for idx, aid in enumerate(ALL_SPECIALISTS)
        ]
        return baseline_decisions, []

    lower = symptoms_text.lower()
    existing = existing_evidence_categories or set()
    decisions: list[RoutingDecision] = []
    skipped: list[str] = []

    # Metrics is selected unless metrics evidence already covers the window
    if "metrics" not in existing:
        decisions.append(
            RoutingDecision(
                agent_id="metrics_agent",
                objective="Verify service latency, error rate, and CPU/memory utilization.",
                rationale="Establish quantitative baseline and anomaly scope.",
                expected_evidence=["metrics"],
                priority=1,
                selected=True,
            )
        )
    else:
        skipped.append("metrics_agent")

    if any(
        k in lower
        for k in (
            "sql",
            "query",
            "queries",
            "order",
            "db",
            "database",
            "pool",
            "scan",
            "index",
            "503",
            "concurrent",
            "read-heavy",
            "latency",
            "slow",
        )
    ):
        decisions.append(
            RoutingDecision(
                agent_id="database_agent",
                objective="Inspect slow SQL queries, EXPLAIN plans, and connection pool usage.",
                rationale="Symptoms reference database latency, queries, or connection pool.",
                expected_evidence=["slow_queries", "db_pool"],
                priority=1,
                selected=True,
            )
        )
    else:
        skipped.append("database_agent")

    if any(
        k in lower
        for k in (
            "500",
            "502",
            "503",
            "504",
            "5xx",
            "error",
            "exception",
            "log",
            "timeout",
            "ignore",
            "fail",
        )
    ):
        decisions.append(
            RoutingDecision(
                agent_id="log_agent",
                objective="Inspect service error logs and exception signatures.",
                rationale="Symptoms indicate HTTP errors, exceptions, or log anomalies.",
                expected_evidence=["logs"],
                priority=1,
                selected=True,
            )
        )
    else:
        skipped.append("log_agent")

    if any(k in lower for k in ("deploy", "commit", "release", "regression", "code", "bug", "500")):
        decisions.append(
            RoutingDecision(
                agent_id="code_agent",
                objective="Inspect recent commits and deployment history.",
                rationale="Symptoms suggest recent deployment or application code regression.",
                expected_evidence=["git_commits", "deployments"],
                priority=2,
                selected=True,
            )
        )
    else:
        skipped.append("code_agent")

    if any(
        k in lower
        for k in (
            "inventory",
            "upstream",
            "downstream",
            "dependency",
            "trace",
            "health",
            "502",
            "504",
            "healthy",
            "checkout",
        )
    ):
        decisions.append(
            RoutingDecision(
                agent_id="service_agent",
                objective="Check downstream service health, readiness, and distributed traces.",
                rationale="Symptoms mention dependency failures, health checks, or traces.",
                expected_evidence=["health", "traces"],
                priority=1,
                selected=True,
            )
        )
    else:
        skipped.append("service_agent")

    # Ensure at least metrics + logs if symptom keywords were ambiguous
    if not decisions:
        for aid in ("metrics_agent", "log_agent"):
            if aid in skipped:
                skipped.remove(aid)
            decisions.append(
                RoutingDecision(
                    agent_id=aid,
                    objective=f"Initial triage via {aid} for ambiguous symptoms.",
                    rationale="Fallback minimum triage pair when symptoms lack specific keywords.",
                    expected_evidence=[aid.replace("_agent", "")],
                    priority=1,
                    selected=True,
                )
            )

    # Cap by complexity budget if needed (preserving priority=1 first)
    decisions.sort(key=lambda d: d.priority)
    if len(decisions) > complexity.recommended_specialist_budget:
        kept = decisions[: complexity.recommended_specialist_budget]
        for dropped in decisions[complexity.recommended_specialist_budget :]:
            skipped.append(dropped.agent_id)
        decisions = kept

    return decisions, sorted(set(skipped))
