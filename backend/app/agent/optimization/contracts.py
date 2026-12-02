"""Strongly typed contracts for Phase 12 Multi-Agent Optimization."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

OptimizationMode = Literal["baseline", "optimized", "experimental"]

ComplexityLevel = Literal["SIMPLE", "MODERATE", "COMPLEX", "CRITICAL", "UNKNOWN"]

SufficiencyOutcome = Literal[
    "SUFFICIENT",
    "NEEDS_MORE_EVIDENCE",
    "CONTRADICTORY",
    "BUDGET_EXHAUSTED",
    "INCONCLUSIVE",
]

ReasoningProvenance = Literal[
    "DETERMINISTIC_POLICY_VALIDATION",
    "DETERMINISTIC_TEST_REASONING",
    "REAL_EXTERNAL_AGENT_REASONING",
    "HUMAN_PROVIDED_RESULTS",
    "UNAVAILABLE_REASONING",
]


class OptimizationPolicy(BaseModel):
    """Versioned optimization configuration (mandatory safety controls remain locked)."""

    policy_version: str = "opt-v1"
    mode: OptimizationMode = "baseline"
    adaptive_routing_enabled: bool = False
    task_deduplication_enabled: bool = False
    evidence_caching_enabled: bool = False
    context_compression_enabled: bool = False
    early_stopping_enabled: bool = False
    max_parallel_tasks: int = Field(default=3, ge=1, le=5)
    max_follow_up_rounds: int = Field(default=2, ge=1, le=4)
    cache_ttl_seconds: int = Field(default=60, ge=5, le=600)
    # Mandatory locked safety invariants (cannot be disabled by optimization policy)
    safety_controls_locked: bool = True


class InvestigationComplexityAssessment(BaseModel):
    """Observable-only complexity classification (never uses evaluator labels)."""

    level: ComplexityLevel
    affected_services_count: int = 1
    symptom_count: int = 1
    severity: str = "medium"
    contradictions_count: int = 0
    recent_deployments_count: int = 0
    recommended_specialist_budget: int = 3
    recommended_tool_budget: int = 12
    rationale: str = ""
    assessed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RoutingDecision(BaseModel):
    """Structured Supervisor routing decision for an individual Agent role."""

    agent_id: str
    objective: str
    rationale: str
    expected_evidence: list[str] = Field(default_factory=list)
    priority: int = 1
    depends_on: list[str] = Field(default_factory=list)
    selected: bool = True


class TaskDAGNode(BaseModel):
    """Node in the validated Task Dependency DAG."""

    task_id: str
    agent_id: str
    priority: int = 1
    depends_on: list[str] = Field(default_factory=list)
    status: str = "PENDING"
    parallelizable: bool = True


class TaskDAGSummary(BaseModel):
    """Validated DAG structure with topological order and critical path."""

    nodes: list[TaskDAGNode] = Field(default_factory=list)
    topological_order: list[str] = Field(default_factory=list)
    critical_path: list[str] = Field(default_factory=list)
    is_valid: bool = True


class EvidenceSufficiencyAssessment(BaseModel):
    """Early-stopping evaluation grounded in evidence coverage and contradictions."""

    outcome: SufficiencyOutcome
    evidence_count: int = 0
    independent_groups_count: int = 0
    contradictions_count: int = 0
    remaining_budget_ratio: float = 1.0
    should_stop_collecting: bool = False
    reason: str = ""


class AgentContributionRecord(BaseModel):
    """Per-agent contribution metrics without equating tool volume with value."""

    agent_id: str
    tasks_completed: int = 0
    unique_evidence_refs: int = 0
    duplicate_evidence_refs: int = 0
    findings_accepted: int = 0
    findings_rejected: int = 0
    tool_calls_used: int = 0
    context_bytes_used: int = 0


class OptimizationTelemetry(BaseModel):
    """Workspace/investigation-level optimization telemetry."""

    policy: OptimizationPolicy
    complexity: InvestigationComplexityAssessment
    routing_decisions: list[RoutingDecision] = Field(default_factory=list)
    skipped_agents: list[str] = Field(default_factory=list)
    task_dag: TaskDAGSummary | None = None
    deduplicated_tasks_count: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    raw_context_bytes: int = 0
    compressed_context_bytes: int = 0
    sufficiency: EvidenceSufficiencyAssessment | None = None
    contributions: list[AgentContributionRecord] = Field(default_factory=list)
    reasoning_provenance: dict[str, ReasoningProvenance] = Field(default_factory=dict)
