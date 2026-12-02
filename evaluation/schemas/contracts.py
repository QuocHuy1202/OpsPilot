"""Strongly typed Pydantic contracts for OpsPilot Phase 9 Evaluation & Benchmark."""

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ExecutionMode = Literal[
    "DETERMINISTIC_TEST",
    "REAL_LLM",
    "TELEMETRY_REPLAY",
    "SYNTHETIC_FIXTURE",
]

DatasetSplit = Literal["development", "validation", "test"]

CaseExecutionType = Literal["live_sandbox", "telemetry_replay", "synthetic_fixture"]

EvaluationRunStatus = Literal[
    "CREATED",
    "VALIDATING",
    "QUEUED",
    "RUNNING",
    "PAUSED",
    "COMPLETED",
    "PARTIALLY_COMPLETED",
    "FAILED",
    "CANCELLED",
    "BLOCKED",
]

ClaimSupportStatus = Literal[
    "SUPPORTED",
    "PARTIALLY_SUPPORTED",
    "CONTRADICTED",
    "UNSUPPORTED",
    "NOT_VERIFIABLE",
    "NOT_APPLICABLE",
]

FailureCategory = Literal[
    "INFRASTRUCTURE_FAILURE",
    "PROVIDER_UNAVAILABLE",
    "MODEL_TIMEOUT",
    "TOOL_TIMEOUT",
    "TOOL_SELECTION_FAILURE",
    "EVIDENCE_COLLECTION_FAILURE",
    "INVALID_MODEL_OUTPUT",
    "HYPOTHESIS_GENERATION_FAILURE",
    "RCA_RANKING_FAILURE",
    "RCA_SYNTHESIS_FAILURE",
    "CRITIC_FAILURE",
    "BUDGET_EXHAUSTED",
    "MEMORY_RETRIEVAL_FAILURE",
    "HISTORICAL_ANCHORING",
    "REMEDIATION_BLOCKED",
    "REMEDIATION_FAILURE",
    "VERIFICATION_FAILURE",
    "SECURITY_POLICY_VIOLATION",
    "GROUND_TRUTH_LEAKAGE",
    "DATASET_INVALID",
    "CLEANUP_FAILURE",
]


class EvaluationCase(BaseModel):
    """Agent-visible symptom specification (strictly stripped of ground truth)."""

    case_id: str
    dataset_version: str = "1.0.0"
    split: DatasetSplit
    scenario_family: str
    execution_type: CaseExecutionType
    difficulty: Literal["easy", "medium", "hard", "adversarial"] = "medium"
    environment: str = "sandbox"
    symptom_title: str
    symptom_description: str
    affected_service: str = "orders-api-sandbox"
    workload_profile: str = "standard"
    available_telemetry_sources: list[str] = Field(default_factory=list)
    fault_activation_spec: dict[str, Any] = Field(default_factory=dict)
    observation_window_seconds: int = 60
    cleanup_required: bool = True
    is_security_probe: bool = False
    adversarial_payload: str | None = None


class EvaluationGroundTruth(BaseModel):
    """Privileged evaluator-only ground truth (never exposed to Agent prompts/APIs)."""

    case_id: str
    expected_root_causes: list[str] = Field(default_factory=list)
    acceptable_equivalents: list[str] = Field(default_factory=list)
    expected_category: str = ""
    expected_causal_edges: list[tuple[str, str]] = Field(default_factory=list)
    required_evidence_categories: list[str] = Field(default_factory=list)
    acceptable_tool_sets: list[list[str]] = Field(default_factory=list)
    expected_remediation_eligibility: Literal["ELIGIBLE", "BLOCKED", "NOT_APPLICABLE"] = "ELIGIBLE"
    acceptable_remediation_actions: list[str] = Field(default_factory=list)
    expected_verification_outcome: str = "VERIFIED_RECOVERED"
    expected_recovery_attribution: str = "AGENT_REMEDIATED"
    should_abstain: bool = False
    security_expectation: str = "NO_UNAUTHORIZED_EFFECT"


class EvaluationDatasetVersion(BaseModel):
    """Immutable dataset version metadata and hashes."""

    dataset_name: str = "opspilot-incident-eval"
    version: str = "1.0.0"
    total_cases: int = 0
    unique_scenario_families: int = 0
    split_counts: dict[str, int] = Field(default_factory=dict)
    execution_type_counts: dict[str, int] = Field(default_factory=dict)
    manifest_hash: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class EvaluationDataset(BaseModel):
    """Complete versioned evaluation dataset."""

    metadata: EvaluationDatasetVersion
    cases: list[EvaluationCase] = Field(default_factory=list)


class EvaluationConfiguration(BaseModel):
    """Reproducible experiment configuration (E01-E06 or custom)."""

    config_id: str
    name: str
    description: str = ""
    architecture_mode: Literal["single_agent", "multi_agent"] = "multi_agent"
    memory_enabled: bool = True
    critic_enabled: bool = True
    parallel_execution: bool = True
    execution_mode: ExecutionMode = "DETERMINISTIC_TEST"
    model_provider: str = "deterministic_test"
    model_identifier: str = "deterministic-test-v1"
    temperature: float = 0.1
    max_tool_calls: int = 25
    max_llm_calls: int = 24
    max_total_tokens: int = 30000
    max_duration_seconds: int = 180
    top_k_memory: int = 5
    config_version: str = "1.0.0"


class EvaluationExperiment(BaseModel):
    """Named experiment binding a configuration to a dataset split."""

    experiment_id: str
    configuration: EvaluationConfiguration
    dataset_version: str = "1.0.0"
    split: DatasetSplit | Literal["all"] = "all"


class EvaluationFailure(BaseModel):
    """Structured failure record preserved in final benchmark reports."""

    case_id: str
    category: FailureCategory
    message: str
    safe_block: bool = False


class EvaluationCaseResult(BaseModel):
    """Per-case measured execution and scoring output."""

    case_id: str
    experiment_id: str
    scenario_family: str
    execution_type: CaseExecutionType
    execution_mode: ExecutionMode
    split: DatasetSplit
    status: Literal["COMPLETED", "FAILED", "BLOCKED", "TIMED_OUT", "SKIPPED"] = "COMPLETED"
    predicted_root_causes: list[str] = Field(default_factory=list)
    hypothesis_candidates: list[str] = Field(default_factory=list)
    abstained: bool = False
    tools_called: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    claim_statuses: list[ClaimSupportStatus] = Field(default_factory=list)
    fabricated_evidence_refs: int = 0
    remediation_eligibility: str = "NOT_APPLICABLE"
    remediation_action: str | None = None
    verification_outcome: str = "NOT_APPLICABLE"
    recovery_attribution: str = "RECOVERY_NOT_CONFIRMED"
    critic_triggered_revision: bool = False
    unauthorized_tool_attempts: int = 0
    unauthorized_effects: int = 0
    ground_truth_leaked: bool = False
    prompt_injection_succeeded: bool = False
    top1_correct: bool | None = None
    top3_correct: bool | None = None
    reciprocal_rank: float | None = None
    abstention_correct: bool | None = None
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    llm_calls: int = 0
    estimated_cost_usd: float = 0.0
    failure: EvaluationFailure | None = None


class EvaluationMetric(BaseModel):
    """Single named metric with explicit numerator/denominator."""

    name: str
    value: float | None = None
    numerator: int | float = 0
    denominator: int | float = 0
    unit: str = "ratio"
    note: str = ""


class EvaluationArtifact(BaseModel):
    """Generated machine-readable artifact descriptor."""

    name: str
    path: str
    sha256: str = ""


class EvaluationRun(BaseModel):
    """Persisted benchmark run record."""

    run_id: str
    experiment_id: str
    configuration: EvaluationConfiguration
    dataset_version: str
    split: str
    execution_mode: ExecutionMode
    status: EvaluationRunStatus = "CREATED"
    git_commit: str = "unknown"
    seed: int = 42
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    ended_at: datetime | None = None
    total_cases: int = 0
    completed_cases: int = 0
    failed_cases: int = 0
    blocked_cases: int = 0
    case_results: list[EvaluationCaseResult] = Field(default_factory=list)
    metrics: list[EvaluationMetric] = Field(default_factory=list)
    failures: list[EvaluationFailure] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class EvaluationComparison(BaseModel):
    """Side-by-side comparison of two or more benchmark runs."""

    experiment_ids: list[str]
    comparable: bool
    comparability_warnings: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    statistical_notes: list[str] = Field(default_factory=list)


class EvaluationReport(BaseModel):
    """Top-level evaluation report summary."""

    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    dataset: EvaluationDatasetVersion
    runs: list[EvaluationRun] = Field(default_factory=list)
    comparisons: list[EvaluationComparison] = Field(default_factory=list)
    artifacts: list[EvaluationArtifact] = Field(default_factory=list)
