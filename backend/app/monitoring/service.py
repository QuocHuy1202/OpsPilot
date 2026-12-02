"""Service layer for Phase 13 Monitoring Rules, Alerts, Scheduler, and Operational Reports."""

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.db.models import (
    Incident,
    Investigation,
    InvestigationTaskRecord,
    MonitoringAlertRecord,
    MonitoringRuleRecord,
    Project,
    ScheduledJobRecord,
    ScheduledJobRunRecord,
)
from app.monitoring.anomaly_detection import evaluate_samples
from app.monitoring.contracts import (
    CreateMonitoringRuleRequest,
    CreateScheduledJobRequest,
    EvaluateRuleRequest,
    MonitoringAlertResponse,
    MonitoringRuleResponse,
    OperationalReportResponse,
    ReportType,
    ScheduledJobResponse,
    ScheduledJobRunResponse,
)
from app.notifications.service import create_notification
from app.services.observability_service import record_audit_log


def to_rule_out(row: MonitoringRuleRecord) -> MonitoringRuleResponse:
    return MonitoringRuleResponse(
        id=row.id,
        workspace_id=row.workspace_id,
        project_id=row.project_id,
        name=row.name,
        service_name=row.service_name,
        metric_name=row.metric_name,
        comparison=row.comparison,
        threshold=row.threshold,
        evaluation_interval_seconds=row.evaluation_interval_seconds,
        observation_window_seconds=row.observation_window_seconds,
        min_samples=row.min_samples,
        consecutive_violations_required=row.consecutive_violations_required,
        severity=row.severity,
        cooldown_seconds=row.cooldown_seconds,
        enabled=row.enabled,
        auto_investigation_policy=row.auto_investigation_policy,
        rule_version=row.rule_version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_alert_out(row: MonitoringAlertRecord) -> MonitoringAlertResponse:
    return MonitoringAlertResponse(
        id=row.id,
        workspace_id=row.workspace_id,
        rule_id=row.rule_id,
        service_name=row.service_name,
        fingerprint=row.fingerprint,
        status=row.status,
        severity=row.severity,
        summary=row.summary,
        observed_value=row.observed_value,
        threshold_value=row.threshold_value,
        sample_count=row.sample_count,
        linked_incident_id=row.linked_incident_id,
        linked_investigation_id=row.linked_investigation_id,
        first_observed_at=row.first_observed_at,
        last_observed_at=row.last_observed_at,
        resolved_at=row.resolved_at,
    )


def to_job_out(row: ScheduledJobRecord) -> ScheduledJobResponse:
    return ScheduledJobResponse(
        id=row.id,
        workspace_id=row.workspace_id,
        name=row.name,
        job_type=row.job_type,
        service_name=row.service_name,
        interval_seconds=row.interval_seconds,
        timezone=row.timezone,
        enabled=row.enabled,
        max_retries=row.max_retries,
        next_run_at=row.next_run_at,
        last_run_at=row.last_run_at,
        created_at=row.created_at,
    )


def to_job_run_out(row: ScheduledJobRunRecord) -> ScheduledJobRunResponse:
    return ScheduledJobRunResponse(
        id=row.id,
        job_id=row.job_id,
        workspace_id=row.workspace_id,
        status=row.status,
        attempt=row.attempt,
        idempotency_key=row.idempotency_key,
        summary=row.summary,
        output=dict(row.output_json or {}),
        started_at=row.started_at,
        completed_at=row.completed_at,
    )


def _alert_fingerprint(rule: MonitoringRuleRecord) -> str:
    raw = f"{rule.workspace_id}:{rule.id}:{rule.service_name}:{rule.metric_name}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


async def create_monitoring_rule(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    actor_id: UUID,
    payload: CreateMonitoringRuleRequest,
) -> MonitoringRuleResponse:
    row = MonitoringRuleRecord(
        workspace_id=workspace_id,
        project_id=payload.project_id,
        name=payload.name.strip(),
        service_name=payload.service_name.strip(),
        metric_name=payload.metric_name,
        comparison=payload.comparison,
        threshold=payload.threshold,
        evaluation_interval_seconds=payload.evaluation_interval_seconds,
        observation_window_seconds=payload.observation_window_seconds,
        min_samples=payload.min_samples,
        consecutive_violations_required=payload.consecutive_violations_required,
        severity=payload.severity,
        cooldown_seconds=payload.cooldown_seconds,
        enabled=payload.enabled,
        auto_investigation_policy=payload.auto_investigation_policy,
        created_by=actor_id,
    )
    session.add(row)
    await session.flush()
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="monitoring.rule.created",
        target_type="monitoring_rule",
        target_id=str(row.id),
        metadata={"service": row.service_name, "policy": row.auto_investigation_policy},
    )
    await session.commit()
    await session.refresh(row)
    return to_rule_out(row)


async def evaluate_monitoring_rule(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    rule_id: UUID,
    actor_id: UUID,
    payload: EvaluateRuleRequest,
) -> dict[str, object]:
    """Evaluate a monitoring rule deterministically, deduplicate alerts, and apply auto-policy."""
    rule = (
        await session.execute(
            select(MonitoringRuleRecord).where(
                MonitoringRuleRecord.id == rule_id,
                MonitoringRuleRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if rule is None:
        raise NotFoundError("Monitoring rule not found")

    ev = evaluate_samples(
        samples=payload.samples,
        comparison=rule.comparison,
        threshold=rule.threshold,
        min_samples=rule.min_samples,
        consecutive_required=rule.consecutive_violations_required,
        telemetry_available=payload.telemetry_available,
    )
    now = payload.observed_at or datetime.now(UTC)
    fp = _alert_fingerprint(rule)

    existing_alert = (
        await session.execute(
            select(MonitoringAlertRecord).where(
                MonitoringAlertRecord.workspace_id == workspace_id,
                MonitoringAlertRecord.fingerprint == fp,
                MonitoringAlertRecord.status.in_(("PENDING", "FIRING", "ACKNOWLEDGED")),
            )
        )
    ).scalar_one_or_none()

    if not ev.anomalous:
        # Resolve active alert when normal, NEVER close linked incidents automatically
        if ev.status == "NORMAL" and existing_alert is not None:
            existing_alert.status = "RESOLVED"
            existing_alert.resolved_at = now
            existing_alert.last_observed_at = now
            await session.commit()
            await session.refresh(existing_alert)
        return {
            "evaluation_status": ev.status,
            "anomalous": False,
            "reason": ev.reason,
            "alert": to_alert_out(existing_alert).model_dump(mode="json")
            if existing_alert
            else None,
        }

    # Anomalous: deduplicate against active alert
    if existing_alert is not None:
        existing_alert.last_observed_at = now
        existing_alert.observed_value = ev.observed_value
        existing_alert.sample_count += ev.sample_count
        existing_alert.summary = ev.reason
        await session.commit()
        await session.refresh(existing_alert)
        return {
            "evaluation_status": ev.status,
            "anomalous": True,
            "deduplicated": True,
            "reason": ev.reason,
            "alert": to_alert_out(existing_alert).model_dump(mode="json"),
        }

    alert = MonitoringAlertRecord(
        workspace_id=workspace_id,
        rule_id=rule.id,
        service_name=rule.service_name,
        fingerprint=fp,
        status="FIRING",
        severity=rule.severity,
        summary=ev.reason,
        observed_value=ev.observed_value,
        threshold_value=rule.threshold,
        sample_count=ev.sample_count,
        first_observed_at=now,
        last_observed_at=now,
    )
    session.add(alert)
    await session.flush()

    await create_notification(
        session,
        workspace_id=workspace_id,
        category="monitoring.anomaly",
        severity=rule.severity,
        title=f"Anomaly on {rule.service_name}: {rule.metric_name}",
        message=ev.reason,
        resource_type="monitoring_alert",
        resource_id=str(alert.id),
        deep_link="/monitoring",
        dedup_key=f"alert:{fp}",
    )

    if rule.auto_investigation_policy in (
        "CREATE_INCIDENT",
        "CREATE_INCIDENT_AND_QUEUE_INVESTIGATION",
        "AUTO_INVESTIGATE_WHEN_RUNTIME_READY",
    ):
        proj = (
            await session.execute(
                select(Project).where(Project.workspace_id == workspace_id).limit(1)
            )
        ).scalar_one_or_none()
        if proj is None and rule.project_id is None:
            proj = Project(
                workspace_id=workspace_id,
                owner_id=actor_id,
                name="Default Project",
            )
            session.add(proj)
            await session.flush()
        inc = Incident(
            workspace_id=workspace_id,
            project_id=rule.project_id or proj.id,  # type: ignore[union-attr]
            title=f"[Monitor] {rule.name} ({rule.service_name})",
            description=ev.reason,
            severity=rule.severity,
            status="open",
        )
        session.add(inc)
        await session.flush()
        alert.linked_incident_id = inc.id

        if rule.auto_investigation_policy in (
            "CREATE_INCIDENT_AND_QUEUE_INVESTIGATION",
            "AUTO_INVESTIGATE_WHEN_RUNTIME_READY",
        ):
            cfg = get_settings()
            mode = (
                "antigravity_interactive"
                if cfg.external_agent_runtime_enabled
                else "deterministic_test"
            )
            inv = Investigation(
                workspace_id=workspace_id,
                project_id=inc.project_id,
                service_id=inc.service_id,
                incident_id=inc.id,
                initiated_by=actor_id,
                status="WAITING_FOR_USER" if mode == "antigravity_interactive" else "QUEUED",
                objective=f"Investigate monitoring anomaly: {ev.reason}",
                execution_mode=mode,
                thread_id=f"inv_{rule.id.hex[:12]}_{int(now.timestamp())}",
            )
            session.add(inv)
            await session.flush()
            alert.linked_investigation_id = inv.id
            if mode == "antigravity_interactive":
                session.add(
                    InvestigationTaskRecord(
                        workspace_id=workspace_id,
                        investigation_id=inv.id,
                        task_id=f"ext_{inv.id.hex[:8]}_1",
                        fingerprint=f"ext:{inv.id.hex[:8]}:metrics_agent",
                        assigned_agent_id="metrics_agent",
                        objective=f"Investigate monitoring anomaly: {ev.reason}",
                        status="PENDING",
                        findings_json={"runtime_mode": mode},
                        evidence_refs=[],
                    )
                )

    await session.commit()
    await session.refresh(alert)
    return {
        "evaluation_status": ev.status,
        "anomalous": True,
        "deduplicated": False,
        "reason": ev.reason,
        "alert": to_alert_out(alert).model_dump(mode="json"),
    }


async def create_scheduled_job(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    actor_id: UUID,
    payload: CreateScheduledJobRequest,
) -> ScheduledJobResponse:
    row = ScheduledJobRecord(
        workspace_id=workspace_id,
        name=payload.name.strip(),
        job_type=payload.job_type,
        service_name=payload.service_name,
        interval_seconds=payload.interval_seconds,
        timezone=payload.timezone,
        enabled=payload.enabled,
        max_retries=payload.max_retries,
        next_run_at=datetime.now(UTC) + timedelta(seconds=payload.interval_seconds),
        config_json=payload.config,
        created_by=actor_id,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return to_job_out(row)


async def execute_scheduled_job(
    session: AsyncSession,
    *,
    job: ScheduledJobRecord,
    worker_id: str = "scheduler-worker-1",
    bucket_override: str | None = None,
) -> ScheduledJobRunResponse | None:
    """Acquire distributed lock and execute job idempotently (no duplicate runs)."""
    now = datetime.now(UTC)
    if job.locked_until and job.locked_until > now and job.lock_owner != worker_id:
        return None

    bucket = bucket_override or str(int(now.timestamp()) // max(1, job.interval_seconds))
    idem_key = f"{job.id}:{bucket}"
    existing_run = (
        await session.execute(
            select(ScheduledJobRunRecord).where(ScheduledJobRunRecord.idempotency_key == idem_key)
        )
    ).scalar_one_or_none()
    if existing_run is not None:
        return to_job_run_out(existing_run)

    job.lock_owner = worker_id
    job.locked_until = now + timedelta(seconds=min(300, max(30, job.interval_seconds)))
    await session.flush()

    report = await generate_operational_report(
        session,
        workspace_id=job.workspace_id,
        report_type="CURRENT_SYSTEM_HEALTH",
    )
    run_rec = ScheduledJobRunRecord(
        job_id=job.id,
        workspace_id=job.workspace_id,
        status="COMPLETED",
        attempt=1,
        idempotency_key=idem_key,
        summary=f"Executed {job.job_type}: {report.health_classification}",
        output_json=report.model_dump(mode="json"),
        started_at=now,
        completed_at=datetime.now(UTC),
    )
    session.add(run_rec)

    job.last_run_at = now
    job.next_run_at = now + timedelta(seconds=job.interval_seconds)
    job.lock_owner = None
    job.locked_until = None

    await create_notification(
        session,
        workspace_id=job.workspace_id,
        category="scheduled.report",
        severity="info",
        title=f"Scheduled job completed: {job.name}",
        message=run_rec.summary,
        resource_type="scheduled_job",
        resource_id=str(job.id),
        deep_link="/monitoring",
        dedup_key=f"job:{idem_key}",
    )
    await session.commit()
    await session.refresh(run_rec)
    return to_job_run_out(run_rec)


async def run_due_scheduled_jobs(
    session: AsyncSession, *, worker_id: str = "scheduler-worker-1"
) -> int:
    """Poll and execute enabled scheduled jobs whose next_run_at <= now."""
    now = datetime.now(UTC)
    due = (
        (
            await session.execute(
                select(ScheduledJobRecord).where(
                    ScheduledJobRecord.enabled.is_(True),
                    ScheduledJobRecord.next_run_at <= now,
                )
            )
        )
        .scalars()
        .all()
    )
    executed = 0
    for job in due:
        res = await execute_scheduled_job(session, job=job, worker_id=worker_id)
        if res is not None:
            executed += 1
    return executed


async def generate_operational_report(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    report_type: ReportType,
) -> OperationalReportResponse:
    """Generate deterministic operational report strictly from persisted DB records."""
    open_incidents = int(
        (
            await session.execute(
                select(func.count(Incident.id)).where(
                    Incident.workspace_id == workspace_id,
                    Incident.status.in_(("open", "OPEN")),
                )
            )
        ).scalar_one()
        or 0
    )
    firing_alerts = int(
        (
            await session.execute(
                select(func.count(MonitoringAlertRecord.id)).where(
                    MonitoringAlertRecord.workspace_id == workspace_id,
                    MonitoringAlertRecord.status == "FIRING",
                )
            )
        ).scalar_one()
        or 0
    )
    completed_invs = int(
        (
            await session.execute(
                select(func.count(Investigation.id)).where(
                    Investigation.workspace_id == workspace_id,
                    Investigation.status == "COMPLETED",
                )
            )
        ).scalar_one()
        or 0
    )
    health_class: str = "Healthy"
    if firing_alerts > 0 or open_incidents > 0:
        health_class = "Degraded"

    return OperationalReportResponse(
        report_type=report_type,
        workspace_id=workspace_id,
        generated_at=datetime.now(UTC),
        health_classification=health_class,
        metrics={
            "open_incidents": open_incidents,
            "firing_alerts": firing_alerts,
            "completed_investigations": completed_invs,
        },
        summary=(
            f"Workspace status: {health_class}. Open incidents: {open_incidents}, "
            f"firing alerts: {firing_alerts}, completed investigations: {completed_invs}."
        ),
    )
