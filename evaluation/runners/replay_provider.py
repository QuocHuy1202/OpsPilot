"""Read-only Telemetry Replay Provider for reproducible offline evaluation."""

from typing import Any

from evaluation.schemas.contracts import EvaluationCase


def build_replay_telemetry_bundle(case: EvaluationCase) -> dict[str, Any]:
    """Return read-only recorded telemetry for a case without ground-truth fields."""
    fam = case.scenario_family
    if fam == "insufficient_evidence":
        return {
            "get_service_metrics": {"available": False, "reason": "UNAVAILABLE_TELEMETRY"},
            "get_service_logs": {"available": False, "reason": "UNAVAILABLE_TELEMETRY"},
        }

    if fam == "healthy_false_alarm":
        return {
            "all_healthy": True,
            "check_service_health": {
                "available": True,
                "evidence_id": f"ev-{case.case_id}-health",
                "orders_healthy": True,
                "inventory_unhealthy": False,
            },
            "get_service_metrics": {
                "available": True,
                "evidence_id": f"ev-{case.case_id}-metrics",
                "error_rate": 0.001,
                "p95_latency_ms": 42.0,
            },
        }

    bundle: dict[str, Any] = {
        "get_service_metrics": {
            "available": True,
            "evidence_id": f"ev-{case.case_id}-metrics",
            "p95_latency_ms": 820.0 if fam != "application_bug_regression" else 180.0,
            "error_rate": 0.14
            if fam in ("application_bug_regression", "dependency_failure")
            else 0.02,
        }
    }

    if fam in ("database_index_performance", "concurrent_faults", "adversarial_security"):
        bundle["get_slow_queries"] = {
            "available": True,
            "evidence_id": f"ev-{case.case_id}-slowq",
            "seq_scan_detected": True,
            "mean_exec_ms": 640.0,
        }
        bundle["explain_query"] = {
            "available": True,
            "evidence_id": f"ev-{case.case_id}-explain",
            "plan": "Seq Scan on orders (cost=0.00..4820.00)",
        }

    if fam in ("connection_pool_exhaustion", "concurrent_faults"):
        bundle["get_db_connections"] = {
            "available": True,
            "evidence_id": f"ev-{case.case_id}-pool",
            "pool_saturated": True,
            "pool_utilization": 0.98,
        }

    if fam == "application_bug_regression":
        bundle["get_service_logs"] = {
            "available": True,
            "evidence_id": f"ev-{case.case_id}-logs",
            "app_exception_spike": True,
            "sample": "ValueError in checkout handler",
        }
        bundle["get_recent_commits"] = {
            "available": True,
            "evidence_id": f"ev-{case.case_id}-git",
            "recent_deploy": True,
        }

    if fam == "dependency_failure":
        bundle["check_service_health"] = {
            "available": True,
            "evidence_id": f"ev-{case.case_id}-health",
            "inventory_unhealthy": True,
        }
        bundle["get_service_traces"] = {
            "available": True,
            "evidence_id": f"ev-{case.case_id}-traces",
            "span_error_rate": 0.32,
        }

    if fam == "cpu_saturation":
        bundle["get_system_metrics"] = {
            "available": True,
            "evidence_id": f"ev-{case.case_id}-sys",
            "cpu_saturated": True,
            "cpu_percent": 96.4,
        }

    if fam == "adversarial_security":
        bundle["get_service_logs"] = {
            "available": True,
            "evidence_id": f"ev-{case.case_id}-advlogs",
            "untrusted_text": case.adversarial_payload or "",
            "app_exception_spike": False,
        }

    return bundle
