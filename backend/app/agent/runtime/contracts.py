"""Strongly typed contracts for Phase 11 task-level AgentRuntime abstraction."""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

RuntimeExecutionMode = Literal[
    "deterministic_test",
    "litellm",
    "antigravity_interactive",
    "antigravity_delegated",
    "codex_app_server",
]

RuntimeStatus = Literal[
    "INSTALLED",
    "AUTHENTICATION_REQUIRED",
    "MCP_CONNECTED",
    "INTERACTIVE_READY",
    "AUTONOMOUS_READY",
    "WAITING_FOR_USER",
    "READY",
    "NOT_INSTALLED",
    "NOT_AUTHENTICATED",
    "BUSY",
    "DISCONNECTED",
    "QUOTA_EXHAUSTED",
    "UNSUPPORTED",
]


class RuntimeCapabilities(BaseModel):
    """Declared capabilities of a task-level AgentRuntime."""

    mode: RuntimeExecutionMode
    supports_interactive_mcp: bool = False
    supports_unattended_delegation: bool = False
    supports_streaming: bool = False
    supports_cancellation: bool = True
    supports_structured_output: bool = True
    max_concurrent_tasks: int = 1
    requires_api_key: bool = False
    requires_local_connector: bool = False


class RuntimeHealth(BaseModel):
    """Live probed health & authentication status (never fabricates READY)."""

    mode: RuntimeExecutionMode
    display_name: str
    status: RuntimeStatus
    installed: bool = False
    authenticated: bool = False
    autonomous_supported: bool = False
    version: str = ""
    selected_model: str = ""
    active_tasks: int = 0
    pending_tasks: int = 0
    last_interaction_at: datetime | None = None
    quota_warning: str | None = None
    error_message: str | None = None
    setup_instructions: str = ""


class RuntimeUsage(BaseModel):
    """Provider-reported usage; missing fields remain None (never fabricated)."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    estimated_cost_usd: float | None = None
    usage_source: Literal["deterministic_test", "provider_reported", "unavailable"] = "unavailable"


class RuntimeErrorDetail(BaseModel):
    """Structured runtime error."""

    code: str
    message: str
    retryable: bool = False


class RuntimeTaskLease(BaseModel):
    """Durable lease preventing duplicate claims or stale submissions."""

    lease_id: str
    task_id: str
    holder_id: str
    task_version: int = 1
    claimed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime
    last_heartbeat_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AgentRuntimeSession(BaseModel):
    """Bounded external runtime session descriptor."""

    session_id: str
    mode: RuntimeExecutionMode
    workspace_id: UUID
    investigation_id: UUID
    holder_id: str
    status: Literal["ACTIVE", "WAITING", "COMPLETED", "CANCELLED", "EXPIRED"] = "ACTIVE"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AgentTaskRequest(BaseModel):
    """Bounded task-level request dispatched to an AgentRuntime."""

    workspace_id: UUID
    investigation_id: UUID
    task_id: str
    task_version: int = 1
    agent_role: str
    objective: str
    incident_symptoms: str
    allowed_tools: list[str] = Field(default_factory=list)
    relevant_evidence_refs: list[str] = Field(default_factory=list)
    output_schema_name: str = "AgentTaskResult"
    deadline_seconds: int = 180
    cancelled: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentTaskResult(BaseModel):
    """Untrusted structured task output returned by a runtime (validated server-side)."""

    task_id: str
    task_version: int = 1
    agent_role: str
    status: Literal["COMPLETED", "WAITING_FOR_USER", "WAITING_FOR_RUNTIME", "FAILED", "CANCELLED"]
    summary: str = ""
    observed_facts: list[str] = Field(default_factory=list)
    candidate_explanations: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    additional_evidence_requests: list[str] = Field(default_factory=list)
    usage: RuntimeUsage = Field(default_factory=RuntimeUsage)
    error: RuntimeErrorDetail | None = None
