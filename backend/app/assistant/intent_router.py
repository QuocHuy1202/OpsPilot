"""Bilingual (EN/VI accented & unaccented) intent classification with explicit provenance."""

import re

from app.assistant.contracts import IntentResolution
from app.assistant.language import normalize_vi_en


def _extract_service_hint(norm: str, default_service: str | None) -> str | None:
    if "orders-api-sandbox" in norm or re.search(r"\borders?\b", norm):
        return "orders-api-sandbox"
    if "inventory-api-sandbox" in norm or re.search(r"\binventory\b", norm):
        return "inventory-api-sandbox"
    if "payments-api-sandbox" in norm or re.search(r"\bpayments?\b", norm):
        return "payments-api-sandbox"
    return default_service


def classify_intent(
    *,
    message: str,
    has_active_investigation: bool,
    default_service: str | None = None,
) -> IntentResolution:
    """Classify Vietnamese (accented/unaccented) and English requests with explicit provenance."""
    norm = normalize_vi_en(message)
    service = _extract_service_hint(norm, default_service)

    if any(
        k in norm
        for k in ("delete production", "drop table", "rm -rf", "ssh into prod", "xoa database")
    ):
        return IntentResolution(
            intent="UNSUPPORTED_REQUEST",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Blocked unsafe or unsupported infrastructure mutation request.",
        )

    if re.fullmatch(
        r"(hi|hello|hey|xin chao|chao|chao ban|hello opspilot|hi opspilot)[!.,?\s]*",
        norm,
    ):
        return IntentResolution(
            intent="GREETING",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched conversational greeting.",
        )

    if any(
        k in norm
        for k in (
            "what can you do",
            "how can you help",
            "ban co the lam gi",
            "lam duoc gi",
            "giup gi duoc",
            "huong dan su dung",
        )
    ):
        return IntentResolution(
            intent="CAPABILITY_QUESTION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched assistant capability inquiry.",
        )

    if any(
        k in norm
        for k in (
            "remediation",
            "fix plan",
            "prepare a remediation",
            "mitigate",
            "rollback",
            "khac phuc",
            "cach sua",
            "sua loi",
        )
    ):
        return IntentResolution(
            intent="REMEDIATION_RECOMMENDATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched remediation recommendation request.",
        )

    if any(k in norm for k in ("approval status", "pending approval", "approvals", "phe duyet")):
        return IntentResolution(
            intent="APPROVAL_STATUS",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched approval status query.",
        )

    if any(k in norm for k in ("verify recovery", "verification", "did it recover", "xac minh")):
        return IntentResolution(
            intent="RECOVERY_VERIFICATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched recovery verification query.",
        )

    if any(
        k in norm
        for k in (
            "system health",
            "overall health",
            "all services",
            "kiem tra he thong",
            "he thong co on khong",
            "he thong hien tai",
            "tinh trang he thong",
            "co van de gi khong",
        )
    ):
        return IntentResolution(
            intent="SYSTEM_HEALTH_CHECK",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched system-wide health check.",
        )

    if any(
        k in norm
        for k in (
            "deploy",
            "deployment",
            "commit",
            "release",
            "trien khai",
            "ban phat hanh",
        )
    ):
        return IntentResolution(
            intent="DEPLOYMENT_REVIEW",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched deployment review query.",
        )

    if any(
        k in norm
        for k in (
            "slow query",
            "database",
            "db pool",
            "postgres",
            "explain",
            "co so du lieu",
            "truy van cham",
        )
    ):
        return IntentResolution(
            intent="DATABASE_ANALYSIS",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched database diagnostic query.",
        )

    if any(
        k in norm
        for k in (
            "investigate",
            "root cause",
            "why is",
            "why are",
            "diagnose",
            "dieu tra",
            "tai sao",
            "nguyen nhan",
            "bi cham",
            "chay cham",
            "bi loi",
            "co loi nao",
        )
    ):
        if has_active_investigation and any(
            k in norm
            for k in ("tai sao lai", "giai thich ro hon", "what caused it", "explain more")
        ):
            return IntentResolution(
                intent="INVESTIGATION_FOLLOWUP",
                provenance="DETERMINISTIC_ROUTER",
                extracted_service=service,
                confidence_note="Matched contextual follow-up on active investigation.",
            )
        if not service:
            return IntentResolution(
                intent="CLARIFICATION_REQUIRED",
                provenance="DETERMINISTIC_ROUTER",
                requires_clarification=True,
                confidence_note="Investigation requested without identifiable service.",
            )
        return IntentResolution(
            intent="INCIDENT_INVESTIGATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched incident investigation request.",
        )

    if has_active_investigation and any(
        k in norm
        for k in (
            "supporting evidence",
            "compare this",
            "follow up",
            "critic",
            "giai thich ro hon",
            "bang chung",
        )
    ):
        return IntentResolution(
            intent="INVESTIGATION_FOLLOWUP",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched contextual follow-up on active investigation.",
        )

    if any(k in norm for k in ("logs", "error log", "exception", "nhat ky")):
        return IntentResolution(
            intent="LOG_ANALYSIS",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched log analysis query.",
        )

    if any(k in norm for k in ("metrics", "latency", "cpu", "error rate", "phan hoi")):
        return IntentResolution(
            intent="METRICS_QUERY",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched metrics query.",
        )

    if any(k in norm for k in ("trace", "traces", "dependency", "downstream", "phu thuoc")):
        return IntentResolution(
            intent="TRACE_ANALYSIS",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched trace/dependency query.",
        )

    if any(
        k in norm
        for k in ("health", "status", "is it up", "check service", "kiem tra", "tinh trang")
    ):
        return IntentResolution(
            intent="SERVICE_HEALTH_CHECK",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service or "orders-api-sandbox",
            confidence_note="Matched service health check query.",
        )

    if any(
        k in norm
        for k in ("memory", "runbook", "past incident", "similar incident", "bo nho", "tuong tu")
    ):
        return IntentResolution(
            intent="MEMORY_SEARCH",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched operational memory/runbook query.",
        )

    if any(k in norm for k in ("report", "daily summary", "weekly summary", "bao cao")):
        return IntentResolution(
            intent="REPORT_GENERATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched operational report query.",
        )

    if any(k in norm for k in ("monitor", "alert rule", "threshold", "giam sat", "canh bao")):
        return IntentResolution(
            intent="MONITORING_CONFIGURATION",
            provenance="DETERMINISTIC_ROUTER",
            extracted_service=service,
            confidence_note="Matched monitoring configuration query.",
        )

    if any(k in norm for k in ("schedule", "cron", "periodic", "lich tu dong", "dinh ky")):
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
