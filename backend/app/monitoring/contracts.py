"""Typed contracts for Phase 13 Monitoring Rules, Alerts, Scheduled Jobs, and Reports."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

AutoInvestigationPolicy = Literal[
    "NOTIFY_ONLY",
    "CREATE_INCIDENT",
    "CREATE_INCIDENT_AND_QUEUE_INVESTIGATION",
    "AUTO_INVESTIGATE_WHEN_RUNTIME_READY",
]

AlertStatus = Literal["PENDING", "FIRING", "ACKNOWLEDGED", "RESOLVED", "SUPPRESSED"]
MetricComparison = Literal["gt", "gte", "lt", "lte"]
ReportType = Literal[
    "CURRENT_SYSTEM_HEALTH",
    "DAILY_OPERATIONAL_SUMMARY",
    "WEEKLY_INCIDENT_SUMMARY",
    "SERVICE_RELIABILITY",
    "INVESTIGATION_EFFECTIVENESS",
]


class CreateMonitoringRuleRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    project_id: UUID | None = None
    service_name: str = Field(..., min_length=1, max_length=128)
    metric_name: Literal[
        "service_availability",
        "http_error_rate",
        "request_latency_p95_ms",
        "cpu_utilization",
        "memory_utilization",
        "db_pool_utilization",
        "db_query_latency_ms",
        "dependency_failures",
        "missing_telemetry",
    ]
    comparison: MetricComparison = "gt"
    threshold: float
    evaluation_interval_seconds: int = Field(default=60, ge=10, le=86400)
    observation_window_seconds: int = Field(default=300, ge=30, le=86400)
    min_samples: int = Field(default=1, ge=1, le=100)
    consecutive_violations_required: int = Field(default=1, ge=1, le=20)
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    cooldown_seconds: int = Field(default=300, ge=0, le=86400)
    enabled: bool = True
    auto_investigation_policy: AutoInvestigationPolicy = "NOTIFY_ONLY"


class MonitoringRuleResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    project_id: UUID | None
    name: str
    service_name: str
    metric_name: str
    comparison: str
    threshold: float
    evaluation_interval_seconds: int
    observation_window_seconds: int
    min_samples: int
    consecutive_violations_required: int
    severity: str
    cooldown_seconds: int
    enabled: bool
    auto_investigation_policy: str
    rule_version: int
    created_at: datetime
    updated_at: datetime


class EvaluateRuleRequest(BaseModel):
    samples: list[float] = Field(default_factory=list)
    telemetry_available: bool = True
    observed_at: datetime | None = None


class MonitoringAlertResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    rule_id: UUID
    service_name: str
    fingerprint: str
    status: str
    severity: str
    summary: str
    observed_value: float | None
    threshold_value: float
    sample_count: int
    linked_incident_id: UUID | None
    linked_investigation_id: UUID | None
    first_observed_at: datetime
    last_observed_at: datetime
    resolved_at: datetime | None


class CreateScheduledJobRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    job_type: Literal[
        "PERIODIC_HEALTH_CHECK",
        "DAILY_SYSTEM_SUMMARY",
        "WEEKLY_INCIDENT_SUMMARY",
        "MONITORING_RULE_EVALUATION",
        "OPERATIONAL_REPORT",
    ]
    service_name: str | None = Field(default=None, max_length=128)
    interval_seconds: int = Field(default=300, ge=30, le=604800)
    timezone: str = Field(default="UTC", max_length=64)
    enabled: bool = True
    max_retries: int = Field(default=2, ge=0, le=5)
    config: dict[str, Any] = Field(default_factory=dict)


class ScheduledJobResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    name: str
    job_type: str
    service_name: str | None
    interval_seconds: int
    timezone: str
    enabled: bool
    max_retries: int
    next_run_at: datetime
    last_run_at: datetime | None
    created_at: datetime


class ScheduledJobRunResponse(BaseModel):
    id: UUID
    job_id: UUID
    workspace_id: UUID
    status: str
    attempt: int
    idempotency_key: str
    summary: str
    output: dict[str, Any]
    started_at: datetime
    completed_at: datetime | None


class OperationalReportResponse(BaseModel):
    report_type: ReportType
    workspace_id: UUID
    generated_at: datetime
    health_classification: Literal["Healthy", "Degraded", "Unavailable", "Unknown"]
    metrics: dict[str, Any]
    summary: str
