"""Schemas for workspace-scoped sandbox simulation and load testing."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class SandboxScenarioOut(BaseModel):
    """Investigation-safe scenario catalog entry (no ground truth)."""

    scenario_id: str
    name: str
    description: str
    affected_service: str
    fault_category: str
    expected_symptoms: list[str]
    max_duration_seconds: int
    default_load_target: str


class SandboxStatusOut(BaseModel):
    """Current sandbox lifecycle and dependency health."""

    lifecycle: str
    active_scenario_id: str | None
    activated_at: str | None
    expires_at: str | None
    last_error: str | None
    orders_api_health: str
    inventory_service_health: str


class SandboxApprovalOut(BaseModel):
    """Approval request state for scenario activation."""

    id: UUID
    workspace_id: UUID
    scenario_id: str
    plan_hash: str
    requested_by: UUID
    approved_by: UUID | None
    status: str
    expires_at: datetime


class ScenarioRequestActivationIn(BaseModel):
    """Request approval to activate a scenario."""

    duration_seconds: int = Field(default=120, ge=10, le=300)


class ScenarioActivateIn(BaseModel):
    """Approve and activate a scenario bound to an immutable approval ID and plan hash."""

    approval_id: UUID
    plan_hash: str = Field(min_length=16, max_length=64)
    duration_seconds: int = Field(default=120, ge=10, le=300)


class LoadTestStartIn(BaseModel):
    """Bounded load test request."""

    target: Literal[
        "health",
        "list_orders",
        "customer_orders",
        "order_statistics",
        "create_order",
    ] = "customer_orders"
    concurrency: int = Field(default=5, ge=1, le=50)
    rps: int = Field(default=20, ge=1, le=200)
    duration_seconds: int = Field(default=10, ge=1, le=120)
    timeout_seconds: float = Field(default=3.0, ge=0.2, le=15.0)


class LoadTestRunOut(BaseModel):
    """Load test execution status and measured percentiles."""

    run_id: str
    target: str
    status: str
    concurrency: int
    rps: int
    duration_seconds: int
    started_at: str
    ended_at: str | None
    total_requests: int
    successful_requests: int
    failed_requests: int
    timeout_count: int
    status_codes: dict[str, int]
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    throughput_rps: float
    error_message: str | None


class SymptomIncidentCreateIn(BaseModel):
    """Create an incident record from observed sandbox symptoms (no ground truth)."""

    project_id: UUID
    service_id: UUID | None = None
    severity: Literal["low", "medium", "high", "critical"] = "high"
    title: str = Field(min_length=3, max_length=255)
    observed_symptoms: str = Field(min_length=3, max_length=4000)
