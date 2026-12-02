"""Deterministic evidence quality assessment and provenance validation."""

from datetime import UTC, datetime
from typing import Any

from app.agent.rca.contracts import EvidenceQualityAssessment, HypothesisEvidence

_SOURCE_RELIABILITY: dict[str, float] = {
    "database": 0.95,
    "postgres": 0.95,
    "postgres+metrics": 0.92,
    "metrics": 0.90,
    "prometheus": 0.90,
    "tracing": 0.88,
    "opentelemetry": 0.88,
    "logging": 0.85,
    "structured_logs": 0.85,
    "service": 0.85,
    "http_health": 0.85,
    "service_registry": 0.85,
    "git": 0.90,
    "deployment": 0.88,
    "deployments": 0.88,
}

_DIRECT_SOURCES = frozenset(
    {
        "database",
        "postgres",
        "postgres+metrics",
        "logging",
        "structured_logs",
        "tracing",
        "opentelemetry",
        "service",
        "http_health",
        "service_registry",
        "metrics",
        "prometheus",
    }
)


def _parse_iso_utc(raw: Any) -> datetime | None:
    if not raw:
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(UTC) if raw.tzinfo else raw.replace(tzinfo=UTC)
    if isinstance(raw, str):
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None


def _compute_independence_group(ev: dict[str, Any]) -> str:
    """Group correlated evidence derived from the same underlying telemetry source."""
    source_type = str(ev.get("source_type", "unknown")).lower()
    source_service = str(ev.get("source_service", "unknown")).lower()
    source_ref = str(ev.get("source_ref", "")).lower()
    if source_type in ("metrics", "prometheus") or "prometheus" in source_ref:
        return f"telemetry:prometheus:{source_service}"
    if source_type in ("logging", "structured_logs", "tracing", "opentelemetry") and (
        "orders-api" in source_service or "log" in source_ref or "trace" in source_ref
    ):
        return f"telemetry:app_logs_traces:{source_service}"
    if source_type in ("database", "postgres", "postgres+metrics"):
        return f"telemetry:postgres:{source_service or 'sandbox-db'}"
    if source_type in ("git", "deployment", "deployments"):
        return f"scm:git_deploy:{source_service}"
    if source_type in ("service", "http_health", "service_registry"):
        return f"telemetry:service:{source_service}"
    return f"other:{source_type}:{source_service}"


def assess_evidence_quality(
    evidence_records: list[dict[str, Any]],
    *,
    reference_time: datetime | None = None,
) -> list[EvidenceQualityAssessment]:
    """Deterministically assess quality, independence, and limitations of collected evidence."""
    now = reference_time or datetime.now(UTC)
    group_counts: dict[str, int] = {}
    for ev in evidence_records:
        grp = _compute_independence_group(ev)
        group_counts[grp] = group_counts.get(grp, 0) + 1

    assessments: list[EvidenceQualityAssessment] = []
    for ev in evidence_records:
        ev_id = str(ev.get("evidence_id", ""))
        if not ev_id:
            continue
        source_type = str(ev.get("source_type", "unknown")).lower()
        source_service = str(ev.get("source_service", "unknown"))
        completeness = str(ev.get("completeness", "complete")).lower()
        obs = ev.get("observation") or {}
        grp = _compute_independence_group(ev)

        reliability = _SOURCE_RELIABILITY.get(source_type, 0.70)
        comp_score = {"complete": 1.0, "partial": 0.6, "empty": 0.1}.get(completeness, 0.5)

        collected_dt = _parse_iso_utc(ev.get("collected_at"))
        if collected_dt is None:
            recency = 0.5
        else:
            age_minutes = max(0.0, (now - collected_dt).total_seconds() / 60.0)
            recency = 1.0 if age_minutes <= 30 else max(0.2, 1.0 - (age_minutes - 30.0) / 180.0)

        time_range = ev.get("observed_time_range") or {}
        temporal_rel = 0.9 if time_range else 0.7
        directness = "DIRECT" if source_type in _DIRECT_SOURCES else "INDIRECT"

        truncated = bool(obs.get("truncated")) or completeness == "partial"
        is_tool_error = bool(obs.get("tool_error")) or str(obs.get("status", "")).upper() in (
            "EXECUTION_ERROR",
            "TIMEOUT",
            "UNAVAILABLE",
        )
        # Multiple records in same independence group reduce marginal independence weight
        grp_n = max(1, group_counts.get(grp, 1))
        independence = round(1.0 / grp_n, 3)

        validity = 0.2 if is_tool_error else (0.75 if truncated else 0.95)
        reproducibility = 0.9 if source_type in ("metrics", "database", "git") else 0.75

        notes: list[str] = []
        sampling_lim = ""
        if truncated:
            sampling_lim = "Evidence output was partial or truncated."
            notes.append(sampling_lim)
        if grp_n > 1:
            notes.append(
                f"Shares underlying source group '{grp}' with {grp_n - 1} other record(s)."
            )
        if is_tool_error:
            notes.append("Record reflects a tool execution failure rather than normal telemetry.")

        overall = (
            0.25 * reliability
            + 0.20 * comp_score
            + 0.15 * recency
            + 0.15 * temporal_rel
            + 0.15 * validity
            + 0.10 * reproducibility
        )
        if truncated:
            overall *= 0.85
        overall = round(max(0.0, min(1.0, overall)), 3)

        assessments.append(
            EvidenceQualityAssessment(
                evidence_id=ev_id,
                source_type=source_type,
                source_service=source_service,
                independence_group=grp,
                source_reliability=round(reliability, 3),
                data_completeness=round(comp_score, 3),
                observation_recency=round(recency, 3),
                temporal_relevance=round(temporal_rel, 3),
                directness=directness,
                measurement_validity=round(validity, 3),
                source_independence=independence,
                reproducibility=round(reproducibility, 3),
                truncated=truncated,
                sampling_limitations=sampling_lim,
                contradiction_present=False,
                is_tool_error=is_tool_error,
                overall_quality_score=overall,
                notes=notes,
            )
        )
    return assessments


def validate_hypothesis_evidence(
    *,
    links: list[HypothesisEvidence],
    evidence_records: list[dict[str, Any]],
    quality_map: dict[str, EvidenceQualityAssessment],
) -> tuple[list[HypothesisEvidence], list[str]]:
    """Reject unknown/fabricated evidence IDs and guard against invalid tool-error evidence."""
    by_id = {str(ev.get("evidence_id")): ev for ev in evidence_records if ev.get("evidence_id")}
    valid: list[HypothesisEvidence] = []
    rejected_reasons: list[str] = []

    for link in links:
        ev = by_id.get(link.evidence_id)
        if ev is None:
            rejected_reasons.append(f"Rejected unknown evidence_id '{link.evidence_id}'")
            continue

        qa = quality_map.get(link.evidence_id)
        if qa and qa.is_tool_error and link.relationship in ("SUPPORTS", "CONTRADICTS"):
            # Tool errors cannot confirm or refute a hypothesis unless they are an operational symptom
            obs_text = link.relevant_observation.lower()
            if "502" not in obs_text and "503" not in obs_text and "timeout" not in obs_text:
                rejected_reasons.append(
                    f"Tool error '{link.evidence_id}' downgraded from {link.relationship} to UNAVAILABLE"
                )
                valid.append(
                    link.model_copy(
                        update={
                            "relationship": "UNAVAILABLE",
                            "quality_score": qa.overall_quality_score,
                            "source_ref": str(ev.get("source_ref", link.source_ref)),
                        }
                    )
                )
                continue

        valid.append(
            link.model_copy(
                update={
                    "quality_score": qa.overall_quality_score if qa else link.quality_score,
                    "source_ref": str(ev.get("source_ref", link.source_ref)),
                }
            )
        )
    return valid, rejected_reasons
