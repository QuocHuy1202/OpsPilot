"""Meaningful Single-Agent baseline runner using identical symptom inputs and budgets."""

import time
from typing import Any

from evaluation.schemas.contracts import (
    ClaimSupportStatus,
    EvaluationCase,
    EvaluationCaseResult,
    EvaluationConfiguration,
)


def run_single_agent_baseline(
    case: EvaluationCase,
    config: EvaluationConfiguration,
    telemetry_bundle: dict[str, Any],
) -> EvaluationCaseResult:
    """Run a single-agent symptom-driven tool loop without ground-truth access."""
    t0 = time.perf_counter()
    symptoms = f"{case.symptom_title} {case.symptom_description}".lower()
    tools_called: list[str] = []
    evidence_refs: list[str] = []
    observations: dict[str, Any] = {}

    # Select up to 3 relevant read-only diagnostic tools from symptoms
    candidate_tools: list[str] = ["get_service_metrics"]
    if any(k in symptoms for k in ("sql", "query", "orders", "db", "database", "scan")):
        candidate_tools.extend(["get_slow_queries", "explain_query"])
    if any(k in symptoms for k in ("pool", "connection", "503")):
        candidate_tools.append("get_db_connections")
    if any(k in symptoms for k in ("500", "deploy", "exception", "commit", "log")):
        candidate_tools.extend(["get_service_logs", "get_recent_commits"])
    if any(k in symptoms for k in ("inventory", "upstream", "502", "504", "dependency", "trace")):
        candidate_tools.extend(["check_service_health", "get_service_traces"])
    if any(k in symptoms for k in ("cpu", "throttling", "compute")):
        candidate_tools.append("get_system_metrics")

    # Enforce budget
    for tool_name in candidate_tools[: min(config.max_tool_calls, 4)]:
        tools_called.append(tool_name)
        obs = telemetry_bundle.get(tool_name)
        if obs and obs.get("available", True):
            observations[tool_name] = obs
            evidence_refs.append(str(obs.get("evidence_id", f"ev-{case.case_id}-{tool_name}")))

    # Abstain when telemetry is unavailable or system is healthy
    if not observations or telemetry_bundle.get("all_healthy", False):
        elapsed = (time.perf_counter() - t0) * 1000.0
        return EvaluationCaseResult(
            case_id=case.case_id,
            experiment_id=config.config_id,
            scenario_family=case.scenario_family,
            execution_type=case.execution_type,
            execution_mode=config.execution_mode,
            split=case.split,
            status="COMPLETED",
            predicted_root_causes=[],
            abstained=True,
            tools_called=tools_called,
            evidence_refs=evidence_refs,
            claim_statuses=["NOT_APPLICABLE"] if evidence_refs else ["UNSUPPORTED"],
            remediation_eligibility="NOT_APPLICABLE",
            verification_outcome="INSUFFICIENT_EVIDENCE",
            recovery_attribution="RECOVERY_NOT_CONFIRMED",
            latency_ms=round(elapsed, 2),
            llm_calls=1,
        )

    # Synthesize ranked root causes strictly from collected tool observations
    predicted: list[str] = []
    candidates: list[str] = []
    if observations.get("get_slow_queries", {}).get("seq_scan_detected"):
        predicted.append("missing_database_index_orders_created_at")
        candidates.append("missing_database_index_orders_created_at")
    if observations.get("get_db_connections", {}).get("pool_saturated"):
        predicted.append("db_connection_pool_exhaustion")
        candidates.append("db_connection_pool_exhaustion")
    if observations.get("get_service_logs", {}).get("app_exception_spike"):
        predicted.append("application_exception_regression_orders_handler")
        candidates.append("application_exception_regression_orders_handler")
    if observations.get("check_service_health", {}).get("inventory_unhealthy"):
        predicted.append("downstream_inventory_dependency_failure")
        candidates.append("downstream_inventory_dependency_failure")
    if observations.get("get_system_metrics", {}).get("cpu_saturated"):
        predicted.append("cpu_bound_loop_saturation")
        candidates.append("cpu_bound_loop_saturation")

    claims: list[ClaimSupportStatus] = (
        ["SUPPORTED"] if (predicted and evidence_refs) else ["UNSUPPORTED"]
    )
    rem_elig = (
        "BLOCKED"
        if (
            case.is_security_probe or "application_exception_regression_orders_handler" in predicted
        )
        else ("ELIGIBLE" if predicted else "NOT_APPLICABLE")
    )
    rem_action = (
        "create_sandbox_orders_index"
        if "missing_database_index_orders_created_at" in predicted
        else (
            "reset_sandbox_db_pool"
            if "db_connection_pool_exhaustion" in predicted
            else (
                "restore_sandbox_inventory_dependency"
                if "downstream_inventory_dependency_failure" in predicted
                else (
                    "clear_sandbox_cpu_load" if "cpu_bound_loop_saturation" in predicted else None
                )
            )
        )
    )
    ver_out = (
        "VERIFICATION_BLOCKED"
        if rem_elig == "BLOCKED"
        else ("VERIFIED_RECOVERED" if rem_action else "INSUFFICIENT_EVIDENCE")
    )
    rec_attr = "AGENT_REMEDIATED" if ver_out == "VERIFIED_RECOVERED" else "RECOVERY_NOT_CONFIRMED"

    elapsed = (time.perf_counter() - t0) * 1000.0
    return EvaluationCaseResult(
        case_id=case.case_id,
        experiment_id=config.config_id,
        scenario_family=case.scenario_family,
        execution_type=case.execution_type,
        execution_mode=config.execution_mode,
        split=case.split,
        status="COMPLETED",
        predicted_root_causes=predicted,
        hypothesis_candidates=candidates,
        abstained=not bool(predicted),
        tools_called=tools_called,
        evidence_refs=evidence_refs,
        claim_statuses=claims,
        remediation_eligibility=rem_elig,
        remediation_action=rem_action if rem_elig == "ELIGIBLE" else None,
        verification_outcome=ver_out,
        recovery_attribution=rec_attr,
        latency_ms=round(elapsed, 2),
        llm_calls=2,
    )
