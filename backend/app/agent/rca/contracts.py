"""Strongly typed Pydantic contracts for Phase 5 Root Cause Analysis."""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

HypothesisStatus = Literal[
    "PROPOSED",
    "UNDER_INVESTIGATION",
    "SUPPORTED",
    "WEAKLY_SUPPORTED",
    "CONTRADICTED",
    "REJECTED",
    "INCONCLUSIVE",
    "SELECTED",
]

EvidenceRelationshipType = Literal[
    "SUPPORTS",
    "CONTRADICTS",
    "NEUTRAL",
    "INSUFFICIENT",
    "UNAVAILABLE",
]

ConfidenceLevel = Literal[
    "HIGH",
    "MEDIUM",
    "LOW",
    "INSUFFICIENT_EVIDENCE",
]

CausalNodeType = Literal[
    "ROOT_CAUSE",
    "TRIGGER",
    "CONTRIBUTING_FACTOR",
    "SYSTEM_EFFECT",
    "SYMPTOM",
    "BUSINESS_IMPACT",
    "UNKNOWN",
]

CausalEdgeType = Literal[
    "CAUSES",
    "CONTRIBUTES_TO",
    "TRIGGERS",
    "CORRELATES_WITH",
    "EXPLAINS",
]

RCAStatus = Literal[
    "NOT_STARTED",
    "GENERATING_HYPOTHESES",
    "ASSESSING_EVIDENCE",
    "RANKING_HYPOTHESES",
    "REQUESTING_EVIDENCE",
    "REVIEWING",
    "COMPLETED",
    "INCONCLUSIVE",
    "FAILED",
    "CANCELLED",
    "BUDGET_EXCEEDED",
]

RCACriticVerdict = Literal[
    "ACCEPT",
    "REQUEST_MORE_EVIDENCE",
    "REQUEST_REVISION",
    "REJECT",
    "INSUFFICIENT_EVIDENCE",
]


class EvidenceQualityAssessment(BaseModel):
    """Transparent deterministic + analytical quality assessment of one evidence record."""

    evidence_id: str
    source_type: str
    source_service: str
    independence_group: str
    source_reliability: float = Field(ge=0.0, le=1.0)
    data_completeness: float = Field(ge=0.0, le=1.0)
    observation_recency: float = Field(ge=0.0, le=1.0)
    temporal_relevance: float = Field(ge=0.0, le=1.0)
    directness: Literal["DIRECT", "INDIRECT"]
    measurement_validity: float = Field(ge=0.0, le=1.0)
    source_independence: float = Field(ge=0.0, le=1.0)
    reproducibility: float = Field(ge=0.0, le=1.0)
    truncated: bool = False
    sampling_limitations: str = ""
    contradiction_present: bool = False
    is_tool_error: bool = False
    overall_quality_score: float = Field(ge=0.0, le=1.0)
    notes: list[str] = Field(default_factory=list)


class HypothesisEvidence(BaseModel):
    """Typed link between a hypothesis and a persisted evidence record."""

    evidence_id: str
    hypothesis_id: str
    relationship: EvidenceRelationshipType
    relevant_observation: str = Field(min_length=1, max_length=1000)
    relevance_score: float = Field(default=0.5, ge=0.0, le=1.0)
    quality_score: float = Field(default=0.5, ge=0.0, le=1.0)
    explanation: str = Field(default="", max_length=1000)
    source_ref: str = ""


class HypothesisScore(BaseModel):
    """Explainable heuristic support score breakdown (not a calibrated probability)."""

    hypothesis_id: str
    weights_version: str = "rca-heuristic-v1"
    is_calibrated_probability: bool = False
    disclaimer: str = (
        "Heuristic engineering score for relative ranking only; not a calibrated probability."
    )
    total_score: float = Field(ge=0.0, le=100.0)
    supporting_strength: float = Field(ge=0.0, le=100.0)
    opposing_penalty: float = Field(ge=0.0, le=100.0)
    evidence_quality_factor: float = Field(ge=0.0, le=1.0)
    evidence_coverage_factor: float = Field(ge=0.0, le=1.0)
    independent_corroboration_count: int = Field(ge=0)
    temporal_consistency_factor: float = Field(ge=0.0, le=1.0)
    causal_plausibility_factor: float = Field(ge=0.0, le=1.0)
    missing_critical_penalty: float = Field(ge=0.0, le=100.0)
    explanation: str = ""


class Hypothesis(BaseModel):
    """Competing root-cause hypothesis with explicit lifecycle and provenance."""

    hypothesis_id: str
    title: str = Field(min_length=3, max_length=300)
    description: str = Field(min_length=3, max_length=2000)
    category: str = Field(default="application", max_length=64)
    affected_service: str = Field(default="unknown", max_length=128)
    affected_resource: str = Field(default="unknown", max_length=128)
    proposed_cause: str = Field(min_length=3, max_length=1000)
    expected_symptoms: list[str] = Field(default_factory=list)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    opposing_evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    causal_explanation: str = ""
    alternative_explanations: list[str] = Field(default_factory=list)
    confidence_level: ConfidenceLevel = "INSUFFICIENT_EVIDENCE"
    support_score: float = Field(default=0.0, ge=0.0, le=100.0)
    status: HypothesisStatus = "PROPOSED"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    revision: int = Field(default=1, ge=1)
    originating_agent_id: str = "root_cause_agent"
    fingerprint: str = ""


class HypothesisRevision(BaseModel):
    """Immutable revision snapshot preserving hypothesis history across rounds."""

    hypothesis_id: str
    revision: int
    previous_status: HypothesisStatus | None = None
    new_status: HypothesisStatus
    support_score: float
    reason: str
    changed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CausalNode(BaseModel):
    """Node in the structured causal graph."""

    node_id: str
    node_type: CausalNodeType
    title: str = Field(min_length=2, max_length=240)
    description: str = Field(default="", max_length=1000)
    evidence_refs: list[str] = Field(default_factory=list)
    confidence_level: ConfidenceLevel = "LOW"


class CausalEdge(BaseModel):
    """Directed edge in the causal graph with explicit relationship type."""

    source_node_id: str
    target_node_id: str
    relationship_type: CausalEdgeType
    evidence_refs: list[str] = Field(default_factory=list)
    explanation: str = Field(default="", max_length=1000)
    confidence_level: ConfidenceLevel = "LOW"


class CausalGraph(BaseModel):
    """Validated directed causal graph (acyclic preferred, feedback loops flagged)."""

    nodes: list[CausalNode] = Field(default_factory=list)
    edges: list[CausalEdge] = Field(default_factory=list)
    has_feedback_loop: bool = False
    validation_errors: list[str] = Field(default_factory=list)
    uncertainty_notes: list[str] = Field(default_factory=list)


class Contradiction(BaseModel):
    """Detected contradiction between observations or hypotheses."""

    contradiction_id: str
    description: str
    evidence_ids: list[str] = Field(default_factory=list)
    hypothesis_ids: list[str] = Field(default_factory=list)
    severity: Literal["LOW", "MEDIUM", "CRITICAL"] = "MEDIUM"
    resolved: bool = False
    resolution_note: str = ""


class FollowUpInvestigationRequest(BaseModel):
    """Typed follow-up investigation request submitted by RCA to Supervisor."""

    request_id: str
    related_hypothesis_id: str
    requested_agent_id: str
    investigation_objective: str = Field(min_length=5, max_length=500)
    missing_evidence_description: str = Field(min_length=3, max_length=500)
    relevant_evidence_refs: list[str] = Field(default_factory=list)
    priority: int = Field(default=1, ge=1, le=5)
    expected_observation: str = Field(default="", max_length=500)
    max_allocated_budget: int = Field(default=3, ge=1, le=6)
    resolved: bool = False


class ConfidenceAssessment(BaseModel):
    """Rule-based qualitative confidence assessment with explicit limitations."""

    confidence_level: ConfidenceLevel
    strong_relevant_evidence: bool = False
    independent_corroboration_count: int = 0
    coherent_causal_explanation: bool = False
    unresolved_critical_contradictions: int = 0
    alternative_explanations_covered: bool = False
    limitations: list[str] = Field(default_factory=list)
    rationale: str = ""


class TimelineEvent(BaseModel):
    """Normalized UTC incident timeline event."""

    event_id: str
    timestamp_utc: datetime
    collection_time_utc: datetime | None = None
    event_kind: Literal[
        "INCIDENT_ONSET",
        "FIRST_SYMPTOM",
        "DEPLOYMENT",
        "GIT_COMMIT",
        "ERROR_ONSET",
        "METRIC_CHANGE",
        "DEPENDENCY_FAILURE",
        "DATABASE_OBSERVATION",
        "RECOVERY_OBSERVATION",
    ]
    source_service: str = ""
    description: str
    evidence_refs: list[str] = Field(default_factory=list)
    timestamp_source: Literal["OBSERVED", "COLLECTED", "INCIDENT_METADATA"] = "OBSERVED"


class RemediationHandoff(BaseModel):
    """Structured read-only handoff contract for Phase 6 Remediation Agent."""

    handoff_version: str = "1.0.0"
    investigation_id: str
    incident_id: str
    selected_root_causes: list[str] = Field(default_factory=list)
    affected_services: list[str] = Field(default_factory=list)
    contributing_factors: list[str] = Field(default_factory=list)
    confidence_level: ConfidenceLevel = "INSUFFICIENT_EVIDENCE"
    evidence_refs: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(
        default_factory=lambda: [
            "No executable remediation commands included in Phase 5",
            "Approval and sandbox verification required before any mutation",
        ]
    )


class RootCauseReport(BaseModel):
    """Structured persisted Root Cause Analysis report."""

    report_id: str
    investigation_id: str
    incident_id: str
    report_version: int = Field(default=1, ge=1)
    rca_status: RCAStatus
    executive_summary: str
    incident_description: str
    affected_services: list[str] = Field(default_factory=list)
    observed_symptoms: list[str] = Field(default_factory=list)
    incident_timeline: list[TimelineEvent] = Field(default_factory=list)
    selected_root_causes: list[Hypothesis] = Field(default_factory=list)
    contributing_factors: list[str] = Field(default_factory=list)
    triggering_events: list[str] = Field(default_factory=list)
    causal_explanation: str = ""
    causal_graph: CausalGraph = Field(default_factory=CausalGraph)
    supporting_evidence: list[HypothesisEvidence] = Field(default_factory=list)
    opposing_evidence: list[HypothesisEvidence] = Field(default_factory=list)
    alternative_hypotheses: list[Hypothesis] = Field(default_factory=list)
    hypothesis_ranking: list[HypothesisScore] = Field(default_factory=list)
    confidence_assessment: ConfidenceAssessment
    observed_impact: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    data_limitations: list[str] = Field(default_factory=list)
    critic_review_status: RCACriticVerdict = "INSUFFICIENT_EVIDENCE"
    investigation_duration_seconds: float = 0.0
    tool_usage: int = 0
    token_usage: dict[str, int] = Field(default_factory=dict)
    estimated_cost_usd: float = 0.0
    termination_reason: str = ""
    remediation_handoff: RemediationHandoff | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RCAReviewResult(BaseModel):
    """Structured Critic Agent review of an RCA synthesis result."""

    verdict: RCACriticVerdict
    explains_symptoms: bool = False
    evidence_refs_valid: bool = False
    causal_explanation_supported: bool = False
    competing_hypotheses_considered: bool = False
    contradictions_addressed: bool = False
    temporal_consistency_ok: bool = False
    confidence_justified: bool = False
    exceeds_evidence: bool = False
    confuses_factor_with_root_cause: bool = False
    unsupported_claims: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    follow_up_requests: list[FollowUpInvestigationRequest] = Field(default_factory=list)
    rationale: str = ""


class RootCauseAnalysisRequest(BaseModel):
    """Input request contract for Root Cause Analysis synthesis."""

    investigation_id: UUID
    incident_id: UUID
    workspace_id: UUID
    objective: str = ""
    incident_context: dict[str, Any] = Field(default_factory=dict)
    specialist_findings: list[dict[str, Any]] = Field(default_factory=list)
    evidence_records: list[dict[str, Any]] = Field(default_factory=list)
    existing_hypotheses: list[Hypothesis] = Field(default_factory=list)
    existing_revisions: list[HypothesisRevision] = Field(default_factory=list)
    candidate_explanations: list[str] = Field(default_factory=list)
    rca_iteration: int = 1
    execution_mode: str = "deterministic_test"


class RootCauseAnalysisResult(BaseModel):
    """Output synthesis contract returned by Root Cause Agent."""

    rca_status: RCAStatus
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    hypothesis_revisions: list[HypothesisRevision] = Field(default_factory=list)
    hypothesis_evidence: list[HypothesisEvidence] = Field(default_factory=list)
    evidence_quality_assessments: list[EvidenceQualityAssessment] = Field(default_factory=list)
    hypothesis_scores: list[HypothesisScore] = Field(default_factory=list)
    causal_graph: CausalGraph = Field(default_factory=CausalGraph)
    incident_timeline: list[TimelineEvent] = Field(default_factory=list)
    selected_root_causes: list[Hypothesis] = Field(default_factory=list)
    contributing_factors: list[str] = Field(default_factory=list)
    triggering_events: list[str] = Field(default_factory=list)
    unresolved_contradictions: list[Contradiction] = Field(default_factory=list)
    confidence_assessment: ConfidenceAssessment
    follow_up_requests: list[FollowUpInvestigationRequest] = Field(default_factory=list)
    llm_calls_used: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    cost_known: bool = True
    warnings: list[str] = Field(default_factory=list)
