"""Workspace-scoped REST APIs for Monitoring, Scheduled Jobs, Notifications, and Reports."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_workspace_role
from app.core.exceptions import NotFoundError
from app.db.models import (
    MonitoringAlertRecord,
    MonitoringRuleRecord,
    ScheduledJobRecord,
    ScheduledJobRunRecord,
    WorkspaceMember,
)
from app.db.session import get_db_session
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
from app.monitoring.service import (
    create_monitoring_rule,
    create_scheduled_job,
    evaluate_monitoring_rule,
    execute_scheduled_job,
    generate_operational_report,
    to_alert_out,
    to_job_out,
    to_job_run_out,
    to_rule_out,
)
from app.notifications.contracts import NotificationListResponse, NotificationResponse
from app.notifications.service import list_notifications, mark_notification_read

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["monitoring-notifications"])


@router.get("/monitoring/rules", response_model=list[MonitoringRuleResponse])
async def api_list_monitoring_rules(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[MonitoringRuleResponse]:
    rows = (
        (
            await session.execute(
                select(MonitoringRuleRecord)
                .where(MonitoringRuleRecord.workspace_id == workspace_id)
                .order_by(MonitoringRuleRecord.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [to_rule_out(r) for r in rows]


@router.post("/monitoring/rules", response_model=MonitoringRuleResponse)
async def api_create_monitoring_rule(
    workspace_id: UUID,
    payload: CreateMonitoringRuleRequest,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MonitoringRuleResponse:
    return await create_monitoring_rule(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        payload=payload,
    )


@router.post("/monitoring/rules/{rule_id}/evaluate")
async def api_evaluate_monitoring_rule(
    workspace_id: UUID,
    rule_id: UUID,
    payload: EvaluateRuleRequest,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, object]:
    return await evaluate_monitoring_rule(
        session,
        workspace_id=workspace_id,
        rule_id=rule_id,
        actor_id=member.user_id,
        payload=payload,
    )


@router.get("/monitoring/alerts", response_model=list[MonitoringAlertResponse])
async def api_list_monitoring_alerts(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[MonitoringAlertResponse]:
    rows = (
        (
            await session.execute(
                select(MonitoringAlertRecord)
                .where(MonitoringAlertRecord.workspace_id == workspace_id)
                .order_by(MonitoringAlertRecord.last_observed_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    return [to_alert_out(r) for r in rows]


@router.post("/monitoring/alerts/{alert_id}/acknowledge", response_model=MonitoringAlertResponse)
async def api_ack_alert(
    workspace_id: UUID,
    alert_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MonitoringAlertResponse:
    row = (
        await session.execute(
            select(MonitoringAlertRecord).where(
                MonitoringAlertRecord.id == alert_id,
                MonitoringAlertRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Alert not found")
    row.status = "ACKNOWLEDGED"
    await session.commit()
    await session.refresh(row)
    return to_alert_out(row)


@router.post("/monitoring/alerts/{alert_id}/resolve", response_model=MonitoringAlertResponse)
async def api_resolve_alert(
    workspace_id: UUID,
    alert_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MonitoringAlertResponse:
    row = (
        await session.execute(
            select(MonitoringAlertRecord).where(
                MonitoringAlertRecord.id == alert_id,
                MonitoringAlertRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Alert not found")
    row.status = "RESOLVED"
    row.resolved_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(row)
    return to_alert_out(row)


@router.get("/scheduled-jobs", response_model=list[ScheduledJobResponse])
async def api_list_scheduled_jobs(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ScheduledJobResponse]:
    rows = (
        (
            await session.execute(
                select(ScheduledJobRecord)
                .where(ScheduledJobRecord.workspace_id == workspace_id)
                .order_by(ScheduledJobRecord.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [to_job_out(r) for r in rows]


@router.post("/scheduled-jobs", response_model=ScheduledJobResponse)
async def api_create_scheduled_job(
    workspace_id: UUID,
    payload: CreateScheduledJobRequest,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ScheduledJobResponse:
    return await create_scheduled_job(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        payload=payload,
    )


@router.post("/scheduled-jobs/{job_id}/trigger", response_model=ScheduledJobRunResponse | None)
async def api_trigger_scheduled_job(
    workspace_id: UUID,
    job_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ScheduledJobRunResponse | None:
    job = (
        await session.execute(
            select(ScheduledJobRecord).where(
                ScheduledJobRecord.id == job_id,
                ScheduledJobRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundError("Scheduled job not found")
    return await execute_scheduled_job(session, job=job, worker_id="manual-api-trigger")


@router.get("/scheduled-jobs/{job_id}/runs", response_model=list[ScheduledJobRunResponse])
async def api_list_scheduled_job_runs(
    workspace_id: UUID,
    job_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ScheduledJobRunResponse]:
    rows = (
        (
            await session.execute(
                select(ScheduledJobRunRecord)
                .where(
                    ScheduledJobRunRecord.job_id == job_id,
                    ScheduledJobRunRecord.workspace_id == workspace_id,
                )
                .order_by(ScheduledJobRunRecord.started_at.desc())
                .limit(25)
            )
        )
        .scalars()
        .all()
    )
    return [to_job_run_out(r) for r in rows]


@router.get("/notifications", response_model=NotificationListResponse)
async def api_list_notifications(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> NotificationListResponse:
    return await list_notifications(session, workspace_id=workspace_id, limit=limit)


@router.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
async def api_mark_notification_read(
    workspace_id: UUID,
    notification_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> NotificationResponse:
    return await mark_notification_read(
        session,
        workspace_id=workspace_id,
        notification_id=notification_id,
    )


@router.get("/reports", response_model=OperationalReportResponse)
async def api_generate_report(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    report_type: Annotated[ReportType, Query()] = "CURRENT_SYSTEM_HEALTH",
) -> OperationalReportResponse:
    return await generate_operational_report(
        session,
        workspace_id=workspace_id,
        report_type=report_type,
    )
