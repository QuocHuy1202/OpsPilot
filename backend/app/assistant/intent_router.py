"""Deterministic + runtime-aware intent classification for OpsPilot Assistant."""

import re

from app.assistant.contracts import IntentResolution

_KNOWN_SERVICES = (
    "orders-api-sandbox",
    "inventory-api-sandbox",
    "payments-api-sandbox",
    "orders",
    "inventory",
    "payments",
)


def _extract_service_hint(text: str, default_service: str | None) -> str | None:
    lower = text.lower()
    if "orders-api-sandbox" in lower or re.search(r"\borders?\b", lower):
        return "orders-api-sandbox"
    if "inventory-api-sandbox" in lower or re.search(r"\binventory\b", lower):
        return "inventory-api-sandbox"
    if "payments-api-sandbox" in lower or re.search(r"\bpayments?\b", lower):
        return "payments-api-sandbox"
    return default_service


def classify_intent(
    *,
    message: str,
    has_active_investigation: bool,
    default_service: str | None = None,
) -> IntentResolution:
    """Classify user intent deterministically and record explicit provenance."""
    text = message.strip()
    lower = text.lower()
    service = _extract_service_hint(text, default_service)

    if any(k in lower for k in ("delete production", "drop table", "rm -rf", "ssh into prod")):
        return IntentResolution(
            intent="UNSUPPORTED_REQUEST",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Blocked unsafe or unsupported infrastructure mutation request.",
        )

    if any(
        k in lower
        for k in ("remediation", "fix plan", "prepare a remediation", "mitigate", "rollback")
    ):
        return IntentResolution(
            intent="REMEDIATION_RECOMMENDATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched explicit remediation recommendation request.",
        )

    if any(k in lower for k in ("approval status", "pending approval", "approvals")):
        return IntentResolution(
            intent="APPROVAL_STATUS",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched approval status query.",
        )

    if any(k in lower for k in ("verify recovery", "verification", "did it recover")):
        return IntentResolution(
            intent="RECOVERY_VERIFICATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched recovery verification query.",
        )

    if any(k in lower for k in ("investigate", "root cause", "why is", "why are", "diagnose")):
        if not service:
            return IntentResolution(
                intent="CLARIFICATION_REQUIRED",
                provenance="DETERMINISTIC_ROUTER",
                requires_clarification=True,
                clarification_prompt=(
                    "Which service should I investigate (for example `orders-api-sandbox`)?"
                ),
                confidence_note="Investigation requested without identifiable service.",
            )
        return IntentResolution(
            intent="INCIDENT_INVESTIGATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched incident investigation request with resolved service.",
        )

    if has_active_investigation and any(
        k in lower
        for k in (
            "what caused it",
            "check the database",
            "supporting evidence",
            "compare this",
            "follow up",
            "critic",
        )
    ):
        return IntentResolution(
            intent="INVESTIGATION_FOLLOWUP",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched contextual follow-up on active investigation.",
        )

    if any(k in lower for k in ("slow query", "database", "db pool", "postgres", "explain")):
        return IntentResolution(
            intent="DATABASE_ANALYSIS",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched database diagnostic query.",
        )

    if any(k in lower for k in ("logs", "error log", "exception")):
        return IntentResolution(
            intent="LOG_ANALYSIS",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched log analysis query.",
        )

    if any(k in lower for k in ("metrics", "latency", "cpu", "error rate")):
        return IntentResolution(
            intent="METRICS_QUERY",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched metrics query.",
        )

    if any(k in lower for k in ("trace", "traces", "dependency", "downstream")):
        return IntentResolution(
            intent="TRACE_ANALYSIS",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched trace/dependency query.",
        )

    if any(k in lower for k in ("commit", "deployment", "deploy", "release")):
        return IntentResolution(
            intent="DEPLOYMENT_REVIEW",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched deployment review query.",
        )

    if any(k in lower for k in ("system health", "overall health", "all services")):
        return IntentResolution(
            intent="SYSTEM_HEALTH_CHECK",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched system-wide health query.",
        )

    if any(k in lower for k in ("health", "status", "is it up", "check service")):
        return IntentResolution(
            intent="SERVICE_HEALTH_CHECK",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched service health check query.",
        )

    if any(k in lower for k in ("memory", "runbook", "past incident", "similar incident")):
        return IntentResolution(
            intent="MEMORY_SEARCH",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched operational memory/runbook query.",
        )

    if any(k in lower for k in ("report", "daily summary", "weekly summary", "summary")):
        return IntentResolution(
            intent="REPORT_GENERATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched operational report query.",
        )

    if any(k in lower for k in ("monitor", "alert rule", "threshold")):
        return IntentResolution(
            intent="MONITORING_CONFIGURATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched monitoring configuration query.",
        )

    if any(k in lower for k in ("schedule", "cron", "periodic", "every day", "every hour")):
        return IntentResolution(
            intent="SCHEDULED_TASK_CONFIGURATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched scheduled task query.",
        )

    return IntentResolution(
        intent="GENERAL_CONVERSATION",
        provenance="DETERMINISTIC_ROUTER",
        extracted_service=service,
        confidence_note="Defaulted to general conversational guidance.",
    )
