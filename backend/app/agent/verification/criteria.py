"""Verification planning, workload comparability, and deterministic criteria evaluation."""

from typing import Any
from uuid import uuid4

from app.agent.verification.contracts import (
    BaselineSnapshot,
    CriterionStatus,
    VerificationCriterion,
    VerificationPlan,
    WorkloadComparability,
)


def build_verification_plan(
    *,
    workspace_id: str,
    investigation_id: str,
    incident_id: str,
    rca_report: dict[str, Any],
    remediation_report: dict[str, Any],
    min_samples: int = 20,
    required_stable_windows: int = 2,
) -> VerificationPlan:
    """Build an immutable VerificationPlan from RCA and remediation execution receipts."""
    exec_obj = remediation_report.get("execution") or {}
    exec_id = str(exec_obj.get("execution_id", ""))
    plan_obj = remediation_report.get("plan") or {}
    steps = plan_obj.get("steps") or []
    action_ids = [str(s.get("action_id", "")) for s in steps]

    criteria: list[VerificationCriterion] = [
        VerificationCriterion(
            criterion_id="crit_health",
            criterion_type="SERVICE_HEALTH",
            description="orders-api-sandbox health endpoint responds healthy",
            required_observation="orders_healthy",
            operator="bool_true",
            threshold=True,
            min_samples=1,
            critical=True,
        ),
        VerificationCriterion(
            criterion_id="crit_ready",
            criterion_type="SERVICE_READINESS",
            description="orders-api-sandbox readiness endpoint responds ready",
            required_observation="orders_ready",
            operator="bool_true",
            threshold=True,
            min_samples=1,
            critical=True,
        ),
        VerificationCriterion(
            criterion_id="crit_error_rate",
            criterion_type="ERROR_RATE",
            description="Post-remediation HTTP error rate <= 2%",
            required_observation="error_rate",
            operator="lte",
            threshold=0.02,
            min_samples=min_samples,
            critical=True,
        ),
        VerificationCriterion(
            criterion_id="crit_p95_latency",
            criterion_type="LATENCY_P95",
            description="Post-remediation p95 latency <= 250ms",
            required_observation="p95_latency_ms",
            operator="lte",
            threshold=250.0,
            min_samples=min_samples,
            critical=True,
        ),
    ]

    if "restore_approved_index" in action_ids:
        criteria.append(
            VerificationCriterion(
                criterion_id="crit_index_valid",
                criterion_type="DATABASE_INDEX_STATE",
                description="Approved composite index ix_orders_customer_id_created_at remains valid",
                required_observation="index_valid",
                operator="bool_true",
                threshold=True,
                min_samples=1,
                critical=True,
            )
        )
    if "recover_sandbox_connection_pool" in action_ids:
        criteria.append(
            VerificationCriterion(
                criterion_id="crit_pool_avail",
                criterion_type="CONNECTION_POOL_AVAILABILITY",
                description="Application DB pool utilization <= 75%",
                required_observation="pool_utilization",
                operator="lte",
                threshold=0.75,
                min_samples=1,
                critical=True,
            )
        )
    if "restore_sandbox_dependency" in action_ids:
        criteria.append(
            VerificationCriterion(
                criterion_id="crit_dep_health",
                criterion_type="DEPENDENCY_HEALTH",
                description="inventory-service-sandbox dependency is healthy",
                required_observation="inventory_healthy",
                operator="bool_true",
                threshold=True,
                min_samples=1,
                critical=True,
            )
        )
    if "restore_approved_application_implementation" in action_ids:
        criteria.append(
            VerificationCriterion(
                criterion_id="crit_cpu",
                criterion_type="CPU_UTILIZATION",
                description="Process CPU utilization <= 75%",
                required_observation="cpu_percent",
                operator="lte",
                threshold=75.0,
                min_samples=1,
                critical=False,
            )
        )

    return VerificationPlan(
        verification_plan_id=f"vplan_{uuid4().hex[:12]}",
        investigation_id=investigation_id,
        incident_id=incident_id,
        workspace_id=workspace_id,
        rca_report_id=str(rca_report.get("report_id", "")),
        remediation_execution_id=exec_id,
        objectives=[
            "Verify original incident symptoms disappeared under comparable workload",
            "Verify action-specific postconditions remain satisfied across observation windows",
            "Check for post-remediation regressions or symptom recurrence",
        ],
        criteria=criteria,
        min_request_samples=min_samples,
        required_stable_windows=required_stable_windows,
    )


def check_workload_comparability(
    *,
    degraded: BaselineSnapshot | None,
    healthy: BaselineSnapshot | None,
    post: BaselineSnapshot | None,
    min_samples: int = 20,
) -> WorkloadComparability:
    """Detect incomparable workloads (e.g. lower latency caused only by lighter traffic)."""
    if post is None:
        return WorkloadComparability(
            comparable=False,
            reason="No post-remediation observation available.",
        )
    ref = degraded or healthy
    ref_count = ref.request_count if ref else 0
    if post.sample_count < min_samples and post.request_count < min_samples:
        return WorkloadComparability(
            comparable=False,
            baseline_request_count=ref_count,
            post_request_count=post.request_count,
            load_ratio=0.0,
            reason=f"Post-remediation sample count ({post.request_count}) below minimum ({min_samples}).",
        )
    if ref_count > 0:
        ratio = round(post.request_count / ref_count, 3)
        if ratio < 0.4:
            return WorkloadComparability(
                comparable=False,
                baseline_request_count=ref_count,
                post_request_count=post.request_count,
                load_ratio=ratio,
                reason=(
                    f"Post-remediation workload ({post.request_count} reqs) is substantially "
                    f"lighter than baseline ({ref_count} reqs, ratio={ratio})."
                ),
            )
        return WorkloadComparability(
            comparable=True,
            baseline_request_count=ref_count,
            post_request_count=post.request_count,
            load_ratio=ratio,
            reason="Post-remediation workload is comparable to reference window.",
        )

    return WorkloadComparability(
        comparable=True,
        baseline_request_count=0,
        post_request_count=post.request_count,
        load_ratio=1.0,
        reason="Sufficient post-remediation samples collected.",
    )


def evaluate_criteria(
    *,
    criteria: list[VerificationCriterion],
    observation: BaselineSnapshot | None,
) -> list[VerificationCriterion]:
    """Deterministically evaluate verification criteria against an observation snapshot."""
    evaluated: list[VerificationCriterion] = []
    for crit in criteria:
        if observation is None:
            evaluated.append(
                crit.model_copy(
                    update={"result": "UNAVAILABLE", "explanation": "No observation snapshot."}
                )
            )
            continue

        if observation.completeness == "empty":
            evaluated.append(
                crit.model_copy(
                    update={
                        "result": "INSUFFICIENT_DATA",
                        "explanation": "Observation completeness is empty.",
                    }
                )
            )
            continue

        if crit.min_samples > 1 and observation.request_count < crit.min_samples:
            evaluated.append(
                crit.model_copy(
                    update={
                        "result": "INSUFFICIENT_DATA",
                        "actual_value": getattr(observation, crit.required_observation, None),
                        "evidence_refs": observation.evidence_refs,
                        "explanation": (
                            f"Sample count {observation.request_count} < required {crit.min_samples}."
                        ),
                    }
                )
            )
            continue

        actual = getattr(observation, crit.required_observation, None)
        if actual is None:
            evaluated.append(
                crit.model_copy(
                    update={
                        "result": "UNAVAILABLE",
                        "explanation": f"Missing metric '{crit.required_observation}'.",
                    }
                )
            )
            continue

        passed = False
        if crit.operator == "bool_true":
            passed = bool(actual) is True
        elif crit.operator == "lte":
            passed = float(actual) <= float(crit.threshold)
        elif crit.operator == "gte":
            passed = float(actual) >= float(crit.threshold)
        elif crit.operator == "eq":
            passed = actual == crit.threshold

        status: CriterionStatus = "PASS" if passed else "FAIL"
        evaluated.append(
            crit.model_copy(
                update={
                    "result": status,
                    "actual_value": actual,
                    "evidence_refs": observation.evidence_refs,
                    "explanation": f"{crit.required_observation}={actual} ({crit.operator} {crit.threshold}) -> {status}",
                }
            )
        )
    return evaluated
