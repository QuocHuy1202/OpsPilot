"""Strongly typed Pydantic contracts for Phase 6 Remediation & Human Approval."""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

EligibilityStatus = Literal[
    "ELIGIBLE",
    "RECOMMENDATION_ONLY",
    "REQUIRES_MORE_EVIDENCE",
    "BLOCKED",
]

RiskLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]

PlanStatus = Literal[
    "DRAFT",
    "VALIDATING",
    "READY_FOR_APPROVAL",
    "PENDING_APPROVAL",
    "APPROVED",
    "REJECTED",
    "EXPIRED",
    "INVALIDATED",
    "CANCELLED",
]

ApprovalStatus = Literal[
    "PENDING",
    "APPROVED",
    "REJECTED",
    "EXPIRED",
    "REVOKED",
    "INVALIDATED",
    "CONSUMED",
]

ExecutionStatus = Literal[
    "QUEUED",
    "PREFLIGHT",
    "EXECUTING",
    "PARTIALLY_EXECUTED",
    "VERIFYING",
    "SUCCEEDED",
    "FAILED",
    "ROLLBACK_REQUIRED",
    "ROLLING_BACK",
    "ROLLED_BACK",
    "ROLLBACK_FAILED",
    "INTERRUPTED",
    "UNKNOWN_OUTCOME",
    "CANCELLED",
]

PostCheckOutcome = Literal[
    "ACTION_SUCCEEDED",
    "POSTCONDITIONS_MET",
    "RECOVERY_OBSERVED",
    "RECOVERY_NOT_CONFIRMED",
    "VERIFICATION_REQUIRED",
]

PlanCriticVerdict = Literal[
    "ACCEPT",
    "REQUEST_REVISION",
    "REQUEST_MORE_EVIDENCE",
    "REJECT",
    "INSUFFICIENT_EVIDENCE",
]


class ActionPrecondition(BaseModel):
    """Precondition checked before executing an action."""

    description: str
    resource: str
    expected_state: str


class ActionPostcondition(BaseModel):
    """Postcondition verified after executing an action."""

    description: str
    resource: str
    expected_state: str


class RemediationActionDefinition(BaseModel):
    """Centralized metadata & policy contract for a registered remediation action."""

    action_id: str
    version: str = "1.0.0"
    description: str
    supported_environment: Literal["sandbox"] = "sandbox"
    supported_resource_types: tuple[str, ...]
    required_permissions: tuple[str, ...] = ("approver", "admin")
    min_risk_level: RiskLevel
    side_effect_class: Literal["schema_index", "pool_release", "service_config", "app_mode"]
    preconditions: list[ActionPrecondition] = Field(default_factory=list)
    postconditions: list[ActionPostcondition] = Field(default_factory=list)
    timeout_seconds: int = Field(default=15, ge=1, le=120)
    idempotent: bool = True
    reversible: bool = True
    rollback_action_id: str | None = None
    rollback_limitation: str = ""
    requires_human_approval: bool = True
    enabled: bool = True
    availability_reason: str = ""


class ActionInvocation(BaseModel):
    """Validated step invocation referencing a registered action."""

    step_index: int = Field(ge=1)
    action_id: str
    target_resource: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=15, ge=1, le=120)


class RollbackAction(BaseModel):
    """Registered rollback step bound to an execution plan."""

    step_index: int = Field(ge=1)
    rollback_action_id: str
    target_resource: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=15, ge=1, le=120)


class RiskAssessment(BaseModel):
    """Deterministic + policy-enforced risk assessment for a candidate or plan."""

    risk_level: RiskLevel
    policy_min_risk_level: RiskLevel
    data_modification_risk: str
    data_loss_risk: str
    locking_behavior: str
    rollback_available: bool
    service_interruption: str
    blocked_by_policy: bool = False
    rationale: str


class RemediationCandidate(BaseModel):
    """Candidate remediation or non-execution strategy."""

    candidate_id: str
    title: str
    description: str
    strategy_type: Literal[
        "EXECUTABLE_ACTION", "MONITOR_ONLY", "ESCALATE", "CONTINUE_INVESTIGATION"
    ]
    target_resource: str
    related_hypothesis_id: str = ""
    evidence_refs: list[str] = Field(default_factory=list)
    proposed_action_ids: list[str] = Field(default_factory=list)
    action_parameters: dict[str, Any] = Field(default_factory=dict)
    expected_benefits: list[str] = Field(default_factory=list)
    expected_operational_impact: str = ""
    risk_assessment: RiskAssessment
    preconditions: list[ActionPrecondition] = Field(default_factory=list)
    rollback_feasible: bool = False
    limitations: list[str] = Field(default_factory=list)
    estimated_duration_seconds: int = 15
    rank_score: float = Field(default=0.0, ge=0.0, le=100.0)
    ranking_explanation: str = ""
    available: bool = True


class RemediationEligibilityResult(BaseModel):
    """Deterministic RCA eligibility gate output."""

    status: EligibilityStatus
    rca_report_id: str
    rca_report_version: int
    blocking_reasons: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    compatible_action_ids: list[str] = Field(default_factory=list)
    checked_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ExecutionPlan(BaseModel):
    """Immutable, versioned, hash-bound remediation execution plan."""

    plan_id: str
    plan_version: int = Field(default=1, ge=1)
    workspace_id: str
    investigation_id: str
    incident_id: str
    rca_report_id: str
    rca_report_version: int
    selected_candidate_id: str
    target_environment: Literal["sandbox"] = "sandbox"
    target_resources: list[str] = Field(default_factory=list)
    plan_objective: str
    steps: list[ActionInvocation] = Field(default_factory=list)
    preconditions: list[ActionPrecondition] = Field(default_factory=list)
    expected_postconditions: list[ActionPostcondition] = Field(default_factory=list)
    risk_assessment: RiskAssessment
    expected_operational_impact: str
    rollback_possible: bool = False
    rollback_steps: list[RollbackAction] = Field(default_factory=list)
    rollback_limitations: list[str] = Field(default_factory=list)
    manual_recovery_instructions: list[str] = Field(default_factory=list)
    timeout_seconds: int = 120
    expires_at: datetime
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    policy_version: str = "remediation-policy-v1"
    plan_hash: str = ""
    status: PlanStatus = "DRAFT"


class PreflightResult(BaseModel):
    """Structured preflight check result before approval or execution."""

    passed: bool
    checks: dict[str, bool] = Field(default_factory=dict)
    failures: list[str] = Field(default_factory=list)
    stale_plan_detected: bool = False
    resource_state_snapshot: dict[str, Any] = Field(default_factory=dict)
    checked_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ApprovalRequest(BaseModel):
    """Immutable approval request bound to an exact plan_hash."""

    approval_id: str
    workspace_id: str
    investigation_id: str
    plan_id: str
    plan_version: int
    plan_hash: str
    requested_actions: list[str] = Field(default_factory=list)
    target_resources: list[str] = Field(default_factory=list)
    risk_level: RiskLevel
    expected_impact: str
    rollback_possible: bool
    requested_by: str
    requested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime
    status: ApprovalStatus = "PENDING"


class ApprovalDecision(BaseModel):
    """Human approval or rejection decision."""

    approval_id: str
    approver_id: str
    decision: Literal["APPROVED", "REJECTED", "REVOKED"]
    reason: str = ""
    decided_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ExecutionStepResult(BaseModel):
    """Single executed action step receipt."""

    step_index: int
    action_id: str
    status: Literal["SUCCEEDED", "FAILED", "UNKNOWN_OUTCOME", "SKIPPED"]
    idempotency_key: str
    pre_state: dict[str, Any] = Field(default_factory=dict)
    post_state: dict[str, Any] = Field(default_factory=dict)
    details: str = ""
    duration_ms: int = 0


class PostExecutionCheck(BaseModel):
    """Deterministic post-execution observation check."""

    outcome: PostCheckOutcome
    checks: dict[str, Any] = Field(default_factory=dict)
    postconditions_met: bool = False
    details: str = ""
    checked_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RollbackResult(BaseModel):
    """Result of executing allowlisted rollback steps."""

    rollback_id: str
    execution_id: str
    status: Literal["ROLLED_BACK", "SKIPPED", "ROLLBACK_FAILED"]
    steps: list[dict[str, Any]] = Field(default_factory=list)
    details: str = ""
    executed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ExecutionResult(BaseModel):
    """Full execution result for an approved remediation plan."""

    execution_id: str
    plan_id: str
    plan_version: int
    plan_hash: str
    approval_id: str
    status: ExecutionStatus
    step_results: list[ExecutionStepResult] = Field(default_factory=list)
    post_check: PostExecutionCheck | None = None
    rollback_result: RollbackResult | None = None
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    ended_at: datetime | None = None
    error_message: str | None = None


class VerificationHandoff(BaseModel):
    """Structured handoff contract for Phase 7 Verification Agent."""

    handoff_version: str = "1.0.0"
    investigation_id: str
    incident_id: str
    rca_report_id: str
    plan_id: str
    execution_id: str
    execution_status: ExecutionStatus
    target_resources: list[str] = Field(default_factory=list)
    post_check_outcome: PostCheckOutcome = "VERIFICATION_REQUIRED"
    verification_required: bool = True


class RemediationReport(BaseModel):
    """Persisted Remediation Report summarizing eligibility, plan, approval, and outcome."""

    report_id: str
    investigation_id: str
    incident_id: str
    rca_report_id: str
    eligibility: RemediationEligibilityResult
    selected_candidate: RemediationCandidate | None = None
    plan: ExecutionPlan | None = None
    approval_status: ApprovalStatus | None = None
    execution: ExecutionResult | None = None
    verification_handoff: VerificationHandoff | None = None
    limitations: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RemediationPlanReviewResult(BaseModel):
    """Critic Agent review of a proposed remediation plan."""

    verdict: PlanCriticVerdict
    aligned_with_rca: bool = False
    safer_alternative_exists: bool = False
    risks_accurate: bool = False
    preconditions_sufficient: bool = False
    rollback_feasible: bool = False
    authorized_resources_only: bool = False
    issues: list[str] = Field(default_factory=list)
    rationale: str = ""


class RemediationRequest(BaseModel):
    """Input request for RemediationAgent planning."""

    workspace_id: UUID
    investigation_id: UUID
    incident_id: UUID
    rca_report: dict[str, Any]
    requested_by: str
    execution_mode: str = "deterministic_test"
