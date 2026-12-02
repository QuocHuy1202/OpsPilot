"""Strongly typed Pydantic contracts for Phase 7 Long-term Memory."""

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

MemoryType = Literal["EPISODIC", "SEMANTIC", "PROCEDURAL"]

MemoryStatus = Literal[
    "DRAFT",
    "UNVERIFIED",
    "VERIFIED",
    "REVIEW_REQUIRED",
    "STALE",
    "SUPERSEDED",
    "REJECTED",
    "ARCHIVED",
]

OutcomeLabel = Literal[
    "VERIFIED_SUCCESS",
    "FAILED_EXPERIENCE",
    "BLOCKED_EXPERIENCE",
    "INCONCLUSIVE_EXPERIENCE",
]

FeedbackCategory = Literal[
    "RELEVANT",
    "NOT_RELEVANT",
    "PARTIALLY_RELEVANT",
    "OUTDATED",
    "CONTRADICTED",
    "USEFUL_DIAGNOSTIC_HINT",
    "MISLEADING_DIAGNOSTIC_HINT",
]


class MemoryProvenance(BaseModel):
    """Provenance linking a memory record to its source incident and reports."""

    workspace_id: str
    project_id: str = ""
    service_name: str = ""
    source_incident_id: str
    source_investigation_id: str
    source_rca_report_id: str = ""
    source_remediation_execution_id: str = ""
    source_verification_run_id: str = ""
    evidence_refs: list[str] = Field(default_factory=list)


class MemoryQualityAssessment(BaseModel):
    """Deterministic admission quality assessment for a memory record."""

    passed: bool
    assigned_status: MemoryStatus
    evidence_valid: bool = False
    verification_confirmed: bool = False
    reasons: list[str] = Field(default_factory=list)


class MemoryRecord(BaseModel):
    """Workspace-scoped episodic, semantic, or procedural memory record."""

    memory_id: str
    workspace_id: str
    service_name: str
    memory_type: MemoryType
    title: str
    summary: str
    symptoms: list[str] = Field(default_factory=list)
    root_cause_summary: str = ""
    remediation_action_id: str = ""
    outcome_label: OutcomeLabel = "INCONCLUSIVE_EXPERIENCE"
    status: MemoryStatus = "UNVERIFIED"
    content_version: int = 1
    content_hash: str = ""
    provenance: MemoryProvenance
    content_json: dict[str, Any] = Field(default_factory=dict)
    embedding_model: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    last_validated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class MemoryRetrievalQuery(BaseModel):
    """Bounded workspace-scoped retrieval query."""

    workspace_id: str
    query_text: str = Field(min_length=2, max_length=500)
    service_name: str | None = None
    memory_types: list[MemoryType] = Field(
        default_factory=lambda: ["EPISODIC", "SEMANTIC", "PROCEDURAL"]  # type: ignore[arg-type]
    )
    include_unverified: bool = False
    top_k: int = Field(default=5, ge=1, le=20)


class MemoryRetrievalItem(BaseModel):
    """Single ranked memory result with provenance and ranking explanation."""

    memory: MemoryRecord
    lexical_score: float = 0.0
    semantic_score: float | None = None
    fused_score: float = 0.0
    explanation: str = ""


class MemoryRetrievalResult(BaseModel):
    """Structured hybrid or lexical retrieval result."""

    retrieval_mode: Literal["lexical", "hybrid"] = "lexical"
    semantic_status: Literal["ENABLED", "BLOCKED"] = "BLOCKED"
    items: list[MemoryRetrievalItem] = Field(default_factory=list)
    total_candidates: int = 0
    truncated_by_budget: bool = False
