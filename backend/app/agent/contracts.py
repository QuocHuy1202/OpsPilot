"""Strongly typed Multi-Agent contracts, task schemas, and future phase interfaces."""

from datetime import datetime
from typing import Any, Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, Field

AgentId = Literal[
    "supervisor",
    "metrics_agent",
    "log_agent",
    "database_agent",
    "code_agent",
    "service_agent",
    "critic_agent",
    "root_cause_agent",
    "remediation_agent",
    "verification_agent",
]

SpecialistAgentId = Literal[
    "metrics_agent",
    "log_agent",
    "database_agent",
    "code_agent",
    "service_agent",
]

InvestigationStatus = Literal[
    "CREATED",
    "QUEUED",
    "RUNNING",
    "CANCELLING",
    "COMPLETED",
    "INCONCLUSIVE",
    "FAILED",
    "CANCELLED",
    "BUDGET_EXCEEDED",
    "INTERRUPTED",
]

TaskStatus = Literal[
    "PENDING",
    "RUNNING",
    "COMPLETED",
    "PARTIAL",
    "FAILED",
    "CANCELLED",
    "BUDGET_EXCEEDED",
]

SupervisorDecisionType = Literal[
    "DISPATCH_TASKS",
    "REPLAN",
    "REQUEST_ADDITIONAL_EVIDENCE",
    "REQUEST_CRITIC_REVIEW",
    "RUN_ROOT_CAUSE_ANALYSIS",
    "REQUEST_RCA_CRITIC_REVIEW",
    "FINALIZE_RCA",
    "FINALIZE_INVESTIGATION",
    "FINALIZE_INCONCLUSIVE",
    "STOP_BUDGET_EXCEEDED",
    "STOP_CANCELLED",
]

CriticVerdict = Literal[
    "ACCEPT",
    "REQUEST_MORE_EVIDENCE",
    "CONTRADICTORY_EVIDENCE",
    "INSUFFICIENT_EVIDENCE",
]

FindingClassification = Literal[
    "OBSERVED_FACT",
    "INFERENCE",
    "CANDIDATE_EXPLANATION",
    "CONTRADICTION",
    "UNKNOWN",
]


class TaskAllocation(BaseModel):
    """Supervisor task assignment specification."""

    assigned_agent_id: SpecialistAgentId
    objective: str = Field(min_length=3, max_length=500)
    priority: int = Field(default=1, ge=1, le=5)
    max_tool_calls: int = Field(default=4, ge=1, le=8)


class InvestigationTask(BaseModel):
    """Tracked delegated investigation task."""

    task_id: str
    fingerprint: str
    parent_task_id: str | None = None
    assigned_agent_id: SpecialistAgentId
    objective: str
    relevant_context: dict[str, Any] = Field(default_factory=dict)
    evidence_refs: list[str] = Field(default_factory=list)
    priority: int = 1
    status: TaskStatus = "PENDING"
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    execution_deadline: datetime | None = None
    allocated_budget: int = 4
    attempt_count: int = 0


class ClaimRecord(BaseModel):
    """Single factual or analytical claim referencing collected evidence."""

    classification: FindingClassification
    statement: str
    evidence_refs: list[str] = Field(default_factory=list)


class SpecialistOutput(BaseModel):
    """Structured output returned by a specialist worker."""

    task_id: str
    agent_id: SpecialistAgentId
    status: TaskStatus
    findings: list[ClaimRecord] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    observed_facts: list[str] = Field(default_factory=list)
    candidate_explanations: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    recommended_follow_up: list[str] = Field(default_factory=list)
    tool_calls_used: int = 0
    llm_calls_used: int = 0
    tokens_used: int = 0
    estimated_cost_usd: float = 0.0
    warnings: list[str] = Field(default_factory=list)


class SupervisorDecision(BaseModel):
    """Validated structured routing decision produced by Supervisor Agent."""

    decision: SupervisorDecisionType
    rationale: str = Field(min_length=3, max_length=1000)
    plan_steps: list[str] = Field(default_factory=list)
    tasks: list[TaskAllocation] = Field(default_factory=list)
    summary: str = ""
    candidate_explanations: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)


class CriticReviewResult(BaseModel):
    """Structured review output returned by Critic Agent."""

    verdict: CriticVerdict
    supported_claims: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    recommended_follow_up_tasks: list[TaskAllocation] = Field(default_factory=list)
    rationale: str = ""


class AgentDefinition(BaseModel):
    """Static metadata and policy contract for a registered OpsPilot agent."""

    agent_id: AgentId
    name: str
    version: str
    prompt_version: str
    description: str
    responsibilities: list[str]
    allowed_tools: tuple[str, ...]
    required_permissions: tuple[str, ...]
    model_role: Literal["supervisor", "specialist", "critic", "rca", "remediation", "verification"]
    max_tool_calls: int
    max_llm_calls: int
    max_duration_seconds: int
    max_output_bytes: int = 32768
    enabled: bool = True


# --- Future Phase Extension Interfaces (Phases 5-7, not implemented in Phase 4) ---


class RootCauseAgentInterface(Protocol):
    """Phase 5 extension interface for formal root-cause ranking."""

    async def synthesize_root_cause(
        self,
        *,
        investigation_id: UUID,
        evidence_records: list[dict[str, Any]],
        candidate_explanations: list[str],
    ) -> dict[str, Any]: ...


class RemediationAgentInterface(Protocol):
    """Phase 6 extension interface for approval-gated remediation planning."""

    async def propose_remediation(
        self,
        *,
        investigation_id: UUID,
        root_cause: dict[str, Any],
    ) -> dict[str, Any]: ...


class VerificationAgentInterface(Protocol):
    """Phase 7 extension interface for post-remediation sandbox verification."""

    async def verify_remediation(
        self,
        *,
        investigation_id: UUID,
        execution_id: UUID,
    ) -> dict[str, Any]: ...
