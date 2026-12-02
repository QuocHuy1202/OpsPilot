"""Strongly typed contracts for Phase 13 Conversational AI Assistant."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

AssistantIntent = Literal[
    "GREETING",
    "CAPABILITY_QUESTION",
    "GENERAL_CONVERSATION",
    "SYSTEM_HEALTH_CHECK",
    "SERVICE_HEALTH_CHECK",
    "METRICS_QUERY",
    "LOG_ANALYSIS",
    "DATABASE_ANALYSIS",
    "TRACE_ANALYSIS",
    "DEPLOYMENT_REVIEW",
    "INCIDENT_INVESTIGATION",
    "INVESTIGATION_FOLLOWUP",
    "REMEDIATION_RECOMMENDATION",
    "APPROVAL_STATUS",
    "RECOVERY_VERIFICATION",
    "MEMORY_SEARCH",
    "REPORT_GENERATION",
    "MONITORING_CONFIGURATION",
    "SCHEDULED_TASK_CONFIGURATION",
    "CLARIFICATION_REQUIRED",
    "UNSUPPORTED_REQUEST",
]

AssistantRunStatus = Literal[
    "QUEUED",
    "ROUTING",
    "RUNNING",
    "WAITING_FOR_USER",
    "WAITING_FOR_RUNTIME",
    "WAITING_FOR_INVESTIGATION",
    "WAITING_FOR_APPROVAL",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
    "INCONCLUSIVE",
]

WorkflowRoute = Literal[
    "DIRECT_RESPONSE",
    "READ_ONLY_TOOL",
    "DATABASE_DIAGNOSTIC",
    "LANGGRAPH_INVESTIGATION",
    "REMEDIATION_HANDOFF",
    "VERIFICATION_REPORT",
    "MEMORY_LOOKUP",
    "MONITORING_ACTION",
    "REPORT_WORKFLOW",
    "CLARIFY",
]


class IntentResolution(BaseModel):
    """Classified user intent with explicit provenance (never mislabeled as LLM)."""

    intent: AssistantIntent
    provenance: Literal["DETERMINISTIC_ROUTER", "RUNTIME_SEMANTIC_INTERPRETATION"]
    extracted_service: str | None = None
    confidence_note: str = ""
    requires_clarification: bool = False
    clarification_prompt: str | None = None


class ContentBlock(BaseModel):
    """Structured server-validated Assistant response block (no raw executable HTML)."""

    block_type: Literal[
        "text",
        "service_health",
        "metric_summary",
        "log_summary",
        "evidence_refs",
        "investigation_progress",
        "rca_report",
        "remediation_recommendation",
        "approval_request",
        "verification_report",
        "monitoring_rule",
        "scheduled_task",
        "operational_report",
        "runtime_waiting",
    ]
    title: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


class CreateConversationRequest(BaseModel):
    title: str = Field(default="New Operations Chat", min_length=1, max_length=240)
    project_id: UUID | None = None
    service_name: str | None = Field(default=None, max_length=128)
    preferred_runtime: str = Field(default="deterministic_test", max_length=40)


class UpdateConversationRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    status: Literal["ACTIVE", "ARCHIVED"] | None = None
    service_name: str | None = Field(default=None, max_length=128)
    preferred_runtime: str | None = Field(default=None, max_length=40)


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=8000)
    idempotency_key: str | None = Field(default=None, max_length=128)
    service_name: str | None = Field(default=None, max_length=128)
    execution_mode: str | None = Field(default=None, max_length=40)
    external_project_id: UUID | None = None
    language: str | None = Field(default=None, max_length=8)


class ConversationResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    project_id: UUID | None
    user_id: UUID
    title: str
    status: str
    service_name: str | None
    active_investigation_id: UUID | None
    preferred_runtime: str
    summary: str
    resource_links: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    role: str
    content: str
    content_blocks: list[ContentBlock] = Field(default_factory=list)
    evidence_refs: list[dict[str, Any]] = Field(default_factory=list)
    run_id: UUID | None = None
    created_at: datetime


class AssistantRunResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    workspace_id: UUID
    status: str
    intent: str
    intent_provenance: str
    execution_mode: str
    workflow_selected: str
    linked_investigation_id: UUID | None = None
    waiting_instruction: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class SendMessageResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse | None = None
    run: AssistantRunResponse
