"""UTC-normalized incident timeline construction and temporal consistency checks."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.agent.rca.contracts import TimelineEvent


def _to_utc(raw: Any) -> datetime | None:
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


def build_incident_timeline(
    *,
    incident_context: dict[str, Any],
    evidence_records: list[dict[str, Any]],
) -> tuple[list[TimelineEvent], list[str]]:
    """Build a UTC-sorted timeline distinguishing observation time from collection time."""
    events: list[TimelineEvent] = []
    warnings: list[str] = []

    opened_at = _to_utc(incident_context.get("opened_at"))
    if opened_at is not None:
        events.append(
            TimelineEvent(
                event_id=f"tl_{uuid4().hex[:8]}",
                timestamp_utc=opened_at,
                event_kind="INCIDENT_ONSET",
                source_service=str(incident_context.get("service_name", "")),
                description=str(incident_context.get("title") or "Incident opened"),
                evidence_refs=[],
                timestamp_source="INCIDENT_METADATA",
            )
        )

    for ev in evidence_records:
        ev_id = str(ev.get("evidence_id", ""))
        source_type = str(ev.get("source_type", "")).lower()
        source_service = str(ev.get("source_service", ""))
        collected_at = _to_utc(ev.get("collected_at"))
        obs = ev.get("observation") or {}
        time_range = ev.get("observed_time_range") or {}

        obs_ts = _to_utc(
            obs.get("timestamp")
            or obs.get("deployed_at")
            or obs.get("committed_at")
            or time_range.get("start")
        )
        ts = obs_ts or collected_at
        if ts is None:
            warnings.append(f"Evidence '{ev_id}' missing valid UTC timestamp")
            continue

        ts_source: str = "OBSERVED" if obs_ts is not None else "COLLECTED"
        if source_type in ("deployment", "deployments") or "deployed_at" in obs:
            kind = "DEPLOYMENT"
            desc = f"Deployment observed on {source_service}"
        elif source_type == "git" or "committed_at" in obs:
            kind = "GIT_COMMIT"
            desc = f"Git commit history inspected for {source_service}"
        elif source_type in ("database", "postgres", "postgres+metrics"):
            kind = "DATABASE_OBSERVATION"
            desc = f"Database telemetry collected ({ev.get('source_ref', '')})"
        elif source_type in ("logging", "structured_logs", "tracing", "opentelemetry"):
            kind = "ERROR_ONSET"
            desc = f"Log/trace observation on {source_service}"
        elif source_type in ("service", "http_health", "service_registry"):
            kind = "DEPENDENCY_FAILURE" if obs.get("healthy") is False else "METRIC_CHANGE"
            desc = f"Service health check on {source_service}"
        else:
            kind = "METRIC_CHANGE"
            desc = f"Metric observation on {source_service}"

        events.append(
            TimelineEvent(
                event_id=f"tl_{uuid4().hex[:8]}",
                timestamp_utc=ts,
                collection_time_utc=collected_at,
                event_kind=kind,
                source_service=source_service,
                description=desc,
                evidence_refs=[ev_id] if ev_id else [],
                timestamp_source=ts_source,
            )
        )

    events.sort(key=lambda e: e.timestamp_utc)
    return events, warnings
