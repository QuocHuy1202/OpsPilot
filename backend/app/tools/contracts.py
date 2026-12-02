"""Strongly typed tool contracts, execution context, evidence, and result envelopes."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ToolCategory = Literal["metrics", "logging", "database", "git", "service", "tracing"]
RiskClass = Literal[
    "read_only",
    "operational_side_effect",
    "sandbox_mutation",
    "production_mutation",
]
SideEffectClass = Literal["none", "read_probe", "state_change"]
ToolStatus = Literal[
    "SUCCESS",
    "PARTIAL_SUCCESS",
    "INVALID_INPUT",
    "UNAUTHORIZED",
    "FORBIDDEN",
    "TIMEOUT",
    "UNAVAILABLE",
    "RATE_LIMITED",
    "BUDGET_EXCEEDED",
    "CANCELLED",
    "EXECUTION_ERROR",
]
ExecutionSource = Literal["rest", "mcp", "litellm", "agent"]


class RetryPolicy(BaseModel):
    """Bounded retry policy for transient read failures."""

    max_retries: int = Field(default=1, ge=0, le=3)
    backoff_seconds: float = Field(default=0.25, ge=0.05, le=2.0)
    retryable_statuses: tuple[ToolStatus, ...] = ("TIMEOUT", "UNAVAILABLE")


class EvidenceRecord(BaseModel):
    """Provenance-tracked factual observation collected by a tool."""

    evidence_id: str
    source_type: str
    source_service: str
    collected_at: datetime
    observed_time_range: dict[str, str] = Field(default_factory=dict)
    resource_id: str = ""
    observation: dict[str, Any] = Field(default_factory=dict)
    source_ref: str = ""
    completeness: Literal["complete", "partial", "empty"] = "complete"


class ToolError(BaseModel):
    """Structured tool error."""

    code: str
    message: str
    retryable: bool = False


class ToolResultEnvelope(BaseModel):
    """Consistent structured envelope returned by all tool invocations."""

    tool_call_id: UUID
    tool_name: str
    tool_version: str
    status: ToolStatus
    data: dict[str, Any] = Field(default_factory=dict)
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    error: ToolError | None = None
    started_at: datetime
    completed_at: datetime
    duration_ms: int
    source: str
    warnings: list[str] = Field(default_factory=list)
    truncated: bool = False
    pagination: dict[str, Any] | None = None


class ExecutionContext(BaseModel):
    """Trusted server-resolved execution context (never overridden by LLM/caller args)."""

    user_id: UUID
    organization_id: UUID | None = None
    workspace_id: UUID
    role: str
    project_id: UUID | None = None
    service_id: UUID | None = None
    incident_id: UUID | None = None
    agent_run_id: UUID | None = None
    request_id: str
    trace_id: str = ""
    execution_source: ExecutionSource = "rest"
    deadline_utc: datetime | None = None
    remaining_budget_calls: int = Field(default=15, ge=0)


@dataclass
class ProviderOutput:
    """Internal output returned by a tool handler before gateway normalization."""

    data: dict[str, Any]
    evidence: list[EvidenceRecord] = field(default_factory=list)
    source: str = ""
    warnings: list[str] = field(default_factory=list)
    partial: bool = False
    pagination: dict[str, Any] | None = None


class ProviderFailureError(Exception):
    """Typed exception raised by tool providers for deterministic status mapping."""

    def __init__(self, *, status: ToolStatus, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


ToolHandler = Callable[[BaseModel, ExecutionContext], Awaitable[ProviderOutput]]


@dataclass
class ToolDefinition:
    """Registered investigation tool specification."""

    name: str
    version: str
    description: str
    category: ToolCategory
    input_schema: type[BaseModel]
    output_schema: type[BaseModel] | None
    required_permissions: tuple[str, ...]
    timeout_seconds: float
    retry_policy: RetryPolicy
    risk_class: RiskClass
    side_effect_class: SideEffectClass
    max_output_bytes: int
    supported_scopes: tuple[str, ...]
    handler: ToolHandler
    availability_check: str = "always"
    enabled: bool = True


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(UTC)
