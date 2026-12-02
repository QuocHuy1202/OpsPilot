"""Strongly typed Pydantic contracts for Phase 7 Verification Agent."""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

CriterionType = Literal[
    "SERVICE_HEALTH",
    "SERVICE_READINESS",
    "ERROR_RATE",
    "LATENCY_P95",
    "LATENCY_P99",
    "DATABASE_QUERY_DURATION",
    "DATABASE_INDEX_STATE",
    "CONNECTION_POOL_AVAILABILITY",
    "CONNECTION_TIMEOUT_RATE",
    "DEPENDENCY_HEALTH",
    "CPU_UTILIZATION",
    "MEMORY_UTILIZATION",
    "FUNCTIONAL_CORRECTNESS",
    "APPLICATION_VERSION",
    "TRACE_ERROR_RATE",
]

CriterionStatus = Literal[
    "PASS",
    "FAIL",
    "INSUFFICIENT_DATA",
    "UNAVAILABLE",
    "NOT_APPLICABLE",
]

RecoveryClassification = Literal[
    "VERIFIED_RECOVERED",
    "PARTIALLY_RECOVERED",
    "NOT_RECOVERED",
    "REGRESSION_DETECTED",
    "INSUFFICIENT_EVIDENCE",
    "VERIFICATION_BLOCKED",
]

RecoveryAttribution = Literal[
    "AGENT_REMEDIATED",
    "HUMAN_REMEDIATED",
    "EXTERNAL_RECOVERY",
    "EVALUATOR_CLEANUP",
    "RECOVERY_NOT_CONFIRMED",
]

RegressionClassification = Literal[
    "NO_OBSERVED_REGRESSION",
    "SUSPECTED_REGRESSION",
    "CONFIRMED_REGRESSION",
    "INSUFFICIENT_EVIDENCE",
]

VerificationCriticVerdict = Literal[
    "ACCEPT",
    "REQUEST_MORE_EVIDENCE",
    "REQUEST_REVISION",
    "REJECT",
    "INSUFFICIENT_EVIDENCE",
]


class BaselineSnapshot(BaseModel):
    """Observation snapshot for healthy, degraded, or post-remediation windows."""

    period: Literal["HEALTHY_BASELINE", "DEGRADED_INCIDENT", "POST_REMEDIATION"]
    start_time_utc: datetime
    end_time_utc: datetime
    collected_at_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))
    service_name: str = "orders-api-sandbox"
    request_count: int = 0
    request_rate_rps: float = 0.0
    error_rate: float = 0.0
    p50_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0
    p99_latency_ms: float = 0.0
    db_query_duration_ms: float = 0.0
    pool_available: float = 0.0
    pool_utilization: float = 0.0
    cpu_percent: float = 0.0
    memory_mb: float = 0.0
    orders_healthy: bool = False
    orders_ready: bool = False
    inventory_healthy: bool = False
    index_valid: bool = False
    sample_count: int = 0
    provider_source: str = "sandbox_telemetry"
    evidence_refs: list[str] = Field(default_factory=list)
    completeness: Literal["complete", "partial", "empty"] = "complete"
    limitations: list[str] = Field(default_factory=list)


class WorkloadComparability(BaseModel):
    """Assessment of whether post-remediation traffic is comparable to baseline/degraded."""

    comparable: bool
    baseline_request_count: int = 0
    post_request_count: int = 0
    load_ratio: float = 0.0
    reason: str = ""


class VerificationCriterion(BaseModel):
    """Deterministic verification criterion with threshold and evaluation result."""

    criterion_id: str
    criterion_type: CriterionType
    description: str
    required_observation: str
    operator: Literal["lte", "gte", "eq", "bool_true"]
    threshold: float | bool
    min_samples: int = 10
    critical: bool = True
    result: CriterionStatus = "INSUFFICIENT_DATA"
    actual_value: float | bool | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    explanation: str = ""


class MetricComparison(BaseModel):
    """Before/after metric delta between degraded and post-remediation states."""

    metric_name: str
    healthy_baseline: float | None = None
    degraded_value: float | None = None
    post_remediation_value: float | None = None
    delta_from_degraded: float | None = None


class RecoveryAssessment(BaseModel):
    """Structured recovery assessment distinguishing action success from sustained recovery."""

    classification: RecoveryClassification
    recovery_attribution: RecoveryAttribution = "RECOVERY_NOT_CONFIRMED"
    action_succeeded: bool = False
    postconditions_met: bool = False
    improvement_observed: bool = False
    sustained_recovery_verified: bool = False
    stable_windows_passed: int = 0
    required_stable_windows: int = 2
    summary: str = ""
    limitations: list[str] = Field(default_factory=list)


class RegressionAssessment(BaseModel):
    """Structured post-remediation regression assessment."""

    classification: RegressionClassification
    detected_regressions: list[str] = Field(default_factory=list)
    suspected_regressions: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    note: str = ""


class RecurrenceAssessment(BaseModel):
    """Structured incident recurrence assessment."""

    recurrence_detected: bool = False
    recurrence_type: Literal[
        "NONE",
        "CONFIRMED_RECURRENCE",
        "TRANSIENT_FLUCTUATION",
        "UNRESOLVED_ORIGINAL",
    ] = "NONE"
    details: str = ""
    evidence_refs: list[str] = Field(default_factory=list)


class VerificationFollowUpRequest(BaseModel):
    """Typed follow-up investigation request submitted to Supervisor."""

    request_id: str
    requested_agent_id: str
    objective: str
    missing_observation: str
    priority: int = 1


class VerificationReview(BaseModel):
    """Critic Agent review of a VerificationReport."""

    verdict: VerificationCriticVerdict
    addresses_original_symptoms: bool = False
    criteria_meaningful: bool = False
    workload_comparable: bool = False
    samples_sufficient: bool = False
    evidence_refs_valid: bool = False
    recovery_justified: bool = False
    regressions_checked: bool = False
    issues: list[str] = Field(default_factory=list)
    rationale: str = ""


class RollbackRecommendation(BaseModel):
    """Policy-constrained rollback recommendation."""

    recommended: bool = False
    reason: str = ""
    execution_id: str = ""
    failed_criteria: list[str] = Field(default_factory=list)
    available_rollback_actions: list[str] = Field(default_factory=list)
    requires_human_approval: bool = True
    limitations: list[str] = Field(default_factory=list)


class IncidentResolutionRecommendation(BaseModel):
    """Policy-controlled incident closure recommendation."""

    eligible_for_closure: bool = False
    recommended_incident_status: Literal[
        "VERIFYING",
        "RESOLUTION_RECOMMENDED",
        "RESOLVED",
        "REOPENED",
        "ESCALATED",
    ] = "VERIFYING"
    requires_human_confirmation: bool = True
    blocking_reasons: list[str] = Field(default_factory=list)


class VerificationPlan(BaseModel):
    """Immutable, versioned verification plan defined before final observations."""

    verification_plan_id: str
    plan_version: int = 1
    investigation_id: str
    incident_id: str
    workspace_id: str
    rca_report_id: str
    remediation_execution_id: str
    objectives: list[str] = Field(default_factory=list)
    criteria: list[VerificationCriterion] = Field(default_factory=list)
    min_observation_seconds: int = 30
    max_observation_seconds: int = 180
    min_request_samples: int = 100
    required_stable_windows: int = 2
    policy_version: str = "verification-policy-v1"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class VerificationReport(BaseModel):
    """Final persisted Verification Report."""

    run_id: str
    verification_plan: VerificationPlan
    healthy_baseline: BaselineSnapshot | None = None
    degraded_baseline: BaselineSnapshot | None = None
    post_observations: list[BaselineSnapshot] = Field(default_factory=list)
    workload_comparability: WorkloadComparability
    metric_comparisons: list[MetricComparison] = Field(default_factory=list)
    criteria_results: list[VerificationCriterion] = Field(default_factory=list)
    recovery: RecoveryAssessment
    regression: RegressionAssessment
    recurrence: RecurrenceAssessment
    rollback_recommendation: RollbackRecommendation
    resolution_recommendation: IncidentResolutionRecommendation
    critic_review: VerificationReview
    follow_up_requests: list[VerificationFollowUpRequest] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class VerificationRequest(BaseModel):
    """Input request for VerificationAgent."""

    workspace_id: UUID
    investigation_id: UUID
    incident_id: UUID
    rca_report: dict[str, Any]
    remediation_report: dict[str, Any]
    degraded_baseline: BaselineSnapshot | None = None
    healthy_baseline: BaselineSnapshot | None = None
    post_observations: list[BaselineSnapshot] = Field(default_factory=list)
    execution_mode: str = "deterministic_test"
