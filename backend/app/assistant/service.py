"""Application service for Phase 13 Conversational AI Assistant."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.context_builder import build_bounded_context
from app.assistant.contracts import (
    AssistantRunResponse,
    ContentBlock,
    ConversationResponse,
    CreateConversationRequest,
    MessageResponse,
    SendMessageRequest,
    SendMessageResponse,
    UpdateConversationRequest,
)
from app.assistant.intent_router import classify_intent
from app.assistant.language import detect_language
from app.assistant.response_builder import (
    synthesize_capability,
    synthesize_clarification,
    synthesize_greeting,
    synthesize_system_health,
    synthesize_tool_response,
)
from app.assistant.workflow_router import select_workflow
from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.models import (
    AssistantEventRecord,
    AssistantRunRecord,
    ConversationMessageRecord,
    ConversationRecord,
    Incident,
    Investigation,
    InvestigationEvent,
    InvestigationTaskRecord,
    Project,
    RemediationApprovalRecord,
    Service,
    WorkspaceMember,
)
from app.services.observability_service import record_audit_log
from app.tools.catalog import get_tool_gateway
from app.tools.contracts import ExecutionContext


def to_conversation_out(row: ConversationRecord) -> ConversationResponse:
    return ConversationResponse(
        id=row.id,
        workspace_id=row.workspace_id,
        project_id=row.project_id,
        user_id=row.user_id,
        title=row.title,
        status=row.status,
        service_name=row.service_name,
        active_investigation_id=row.active_investigation_id,
        preferred_runtime=row.preferred_runtime,
        summary=row.summary,
        resource_links=dict(row.resource_links_json or {}),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_message_out(row: ConversationMessageRecord) -> MessageResponse:
    blocks = [ContentBlock(**b) for b in (row.content_blocks_json or [])]
    return MessageResponse(
        id=row.id,
        conversation_id=row.conversation_id,
        role=row.role,
        content=row.content,
        content_blocks=blocks,
        evidence_refs=list(row.evidence_refs_json or []),
        run_id=row.run_id,
        created_at=row.created_at,
    )


def to_run_out(row: AssistantRunRecord) -> AssistantRunResponse:
    return AssistantRunResponse(
        id=row.id,
        conversation_id=row.conversation_id,
        workspace_id=row.workspace_id,
        status=row.status,
        intent=row.intent,
        intent_provenance=row.intent_provenance,
        execution_mode=row.execution_mode,
        workflow_selected=row.workflow_selected,
        linked_investigation_id=row.linked_investigation_id,
        waiting_instruction=row.waiting_instruction,
        error_message=row.error_message,
        started_at=row.started_at,
        completed_at=row.completed_at,
        created_at=row.created_at,
    )


async def _append_event(
    session: AsyncSession,
    *,
    run_id: UUID,
    workspace_id: UUID,
    seq: int,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    session.add(
        AssistantEventRecord(
            run_id=run_id,
            workspace_id=workspace_id,
            seq=seq,
            event_type=event_type,
            payload_json=payload,
        )
    )


async def get_owned_conversation(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    conversation_id: UUID,
    user_id: UUID,
    role_name: str,
) -> ConversationRecord:
    row = (
        await session.execute(
            select(ConversationRecord).where(
                ConversationRecord.id == conversation_id,
                ConversationRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Conversation not found")
    if row.user_id != user_id and role_name != "admin":
        raise ForbiddenError("Cannot access another user's private conversation")
    return row


async def create_conversation(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    member: WorkspaceMember,
    payload: CreateConversationRequest,
) -> ConversationResponse:
    conv = ConversationRecord(
        workspace_id=workspace_id,
        project_id=payload.project_id,
        user_id=member.user_id,
        title=payload.title.strip(),
        service_name=payload.service_name,
        preferred_runtime=payload.preferred_runtime,
    )
    session.add(conv)
    await session.flush()
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="assistant.conversation.created",
        target_type="conversation",
        target_id=str(conv.id),
    )
    await session.commit()
    await session.refresh(conv)
    return to_conversation_out(conv)


async def list_conversations(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    user_id: UUID,
    include_archived: bool = False,
) -> list[ConversationResponse]:
    stmt = select(ConversationRecord).where(
        ConversationRecord.workspace_id == workspace_id,
        ConversationRecord.user_id == user_id,
    )
    if not include_archived:
        stmt = stmt.where(ConversationRecord.status != "ARCHIVED")
    rows = (
        (await session.execute(stmt.order_by(ConversationRecord.updated_at.desc()).limit(50)))
        .scalars()
        .all()
    )
    return [to_conversation_out(r) for r in rows]


async def update_conversation(
    session: AsyncSession,
    *,
    conv: ConversationRecord,
    payload: UpdateConversationRequest,
) -> ConversationResponse:
    if payload.title is not None:
        conv.title = payload.title.strip()
    if payload.status is not None:
        conv.status = payload.status
        conv.archived_at = datetime.now(UTC) if payload.status == "ARCHIVED" else None
    if payload.service_name is not None:
        conv.service_name = payload.service_name
    if payload.preferred_runtime is not None:
        conv.preferred_runtime = payload.preferred_runtime
    await session.commit()
    await session.refresh(conv)
    return to_conversation_out(conv)


async def delete_conversation(
    session: AsyncSession,
    *,
    conv: ConversationRecord,
    actor_id: UUID,
) -> None:
    conv_id = str(conv.id)
    ws_id = conv.workspace_id
    await session.delete(conv)
    await record_audit_log(
        session,
        workspace_id=ws_id,
        actor_id=actor_id,
        action="assistant.conversation.deleted",
        target_type="conversation",
        target_id=conv_id,
    )
    await session.commit()


async def send_message(
    session: AsyncSession,
    *,
    conv: ConversationRecord,
    member: WorkspaceMember,
    payload: SendMessageRequest,
    request_id: str,
) -> SendMessageResponse:
    """Process a user turn: classify intent, route to smallest workflow, persist evidence-grounded reply."""
    if payload.idempotency_key:
        existing_user = (
            await session.execute(
                select(ConversationMessageRecord).where(
                    ConversationMessageRecord.conversation_id == conv.id,
                    ConversationMessageRecord.idempotency_key == payload.idempotency_key,
                    ConversationMessageRecord.role == "user",
                )
            )
        ).scalar_one_or_none()
        if existing_user is not None and existing_user.run_id is not None:
            existing_run = (
                await session.execute(
                    select(AssistantRunRecord).where(AssistantRunRecord.id == existing_user.run_id)
                )
            ).scalar_one()
            existing_reply = (
                await session.execute(
                    select(ConversationMessageRecord).where(
                        ConversationMessageRecord.run_id == existing_run.id,
                        ConversationMessageRecord.role == "assistant",
                    )
                )
            ).scalar_one_or_none()
            return SendMessageResponse(
                user_message=to_message_out(existing_user),
                assistant_message=to_message_out(existing_reply) if existing_reply else None,
                run=to_run_out(existing_run),
            )

    runtime_mode = payload.execution_mode or conv.preferred_runtime or "deterministic_test"
    effective_service = payload.service_name or conv.service_name
    resolution = classify_intent(
        message=payload.content,
        has_active_investigation=conv.active_investigation_id is not None,
        default_service=effective_service,
    )
    if resolution.extracted_service and not conv.service_name:
        conv.service_name = resolution.extracted_service
    workflow = select_workflow(resolution.intent)

    now = datetime.now(UTC)
    run = AssistantRunRecord(
        conversation_id=conv.id,
        workspace_id=conv.workspace_id,
        user_id=member.user_id,
        status="RUNNING",
        intent=resolution.intent,
        intent_provenance=resolution.provenance,
        execution_mode=runtime_mode,
        workflow_selected=workflow,
        linked_investigation_id=conv.active_investigation_id,
        started_at=now,
    )
    session.add(run)
    await session.flush()

    user_msg = ConversationMessageRecord(
        conversation_id=conv.id,
        workspace_id=conv.workspace_id,
        role="user",
        content=payload.content,
        idempotency_key=payload.idempotency_key,
        run_id=run.id,
    )
    session.add(user_msg)
    await session.flush()

    seq = 1
    await _append_event(
        session,
        run_id=run.id,
        workspace_id=conv.workspace_id,
        seq=seq,
        event_type="assistant.run.started",
        payload={"run_id": str(run.id), "execution_mode": runtime_mode},
    )
    seq += 1
    await _append_event(
        session,
        run_id=run.id,
        workspace_id=conv.workspace_id,
        seq=seq,
        event_type="assistant.intent.resolved",
        payload={
            "intent": resolution.intent,
            "provenance": resolution.provenance,
            "workflow": workflow,
            "service_name": resolution.extracted_service,
        },
    )

    bounded_ctx = await build_bounded_context(session, conversation=conv)
    blocks: list[ContentBlock] = []
    evidence_refs: list[dict[str, Any]] = []
    reply_text = ""

    exec_ctx = ExecutionContext(
        user_id=member.user_id,
        workspace_id=conv.workspace_id,
        role=member.role.name,
        project_id=conv.project_id,
        request_id=request_id,
        execution_source="rest",
    )
    gateway = get_tool_gateway()
    lang = detect_language(payload.content, payload.language)

    if runtime_mode == "antigravity_interactive" and resolution.intent in (
        "GREETING",
        "CAPABILITY_QUESTION",
    ):
        instruction = (
            f"Use OpsPilot MCP `list_pending_assistant_runs`, read user message '{payload.content[:200]}', "
            f"and call `submit_assistant_response(run_id='{run.id}', content=...)` in {lang.upper()}."
        )
        run.status = "WAITING_FOR_USER"
        run.waiting_instruction = instruction
        reply_text = (
            "Đang chờ **Antigravity AI** trả lời trực tiếp câu hỏi của bạn qua MCP."
            if lang == "vi"
            else "Waiting for **Antigravity AI** to respond directly via MCP."
        )
        blocks.append(
            ContentBlock(
                block_type="runtime_waiting",
                title="Waiting for Antigravity AI",
                data={"run_id": str(run.id), "instruction": instruction},
            )
        )
    elif resolution.intent == "GREETING":
        reply_text = synthesize_greeting(lang, runtime_mode)
        run.status = "COMPLETED"
    elif resolution.intent == "CAPABILITY_QUESTION":
        reply_text = synthesize_capability(lang, runtime_mode)
        run.status = "COMPLETED"
    elif resolution.intent == "UNSUPPORTED_REQUEST":
        reply_text = (
            "Tôi không thể thực hiện thao tác phá hủy hạ tầng, chạy shell tùy ý hay thay đổi production. "
            "Hãy sử dụng công cụ chẩn đoán chỉ đọc hoặc quy trình phê duyệt khắc phục."
            if lang == "vi"
            else "I cannot execute destructive infrastructure, arbitrary shell, or production "
            "mutation requests. Use read-only diagnostics or the human-approved remediation workflow."
        )
        blocks.append(ContentBlock(block_type="text", title="Policy Guard", data={"blocked": True}))
        run.status = "COMPLETED"
    elif resolution.intent == "CLARIFICATION_REQUIRED":
        reply_text = synthesize_clarification(lang)
        blocks.append(
            ContentBlock(
                block_type="text",
                title="Clarification Required",
                data={"needs_service": True},
            )
        )
        run.status = "COMPLETED"
    elif payload.external_project_id is not None:
        from app.projects.service import execute_project_tool

        lower_msg = payload.content.lower()
        proj_tool = (
            "get_project_git_diff"
            if any(k in lower_msg for k in ("git", "diff", "commit", "changes"))
            else "discover_api_routes"
            if any(k in lower_msg for k in ("api", "route", "endpoint"))
            else "search_project_code"
            if any(k in lower_msg for k in ("auth", "bug", "query", "search", "find"))
            else "get_project_overview"
        )
        proj_res = await execute_project_tool(
            session,
            workspace_id=conv.workspace_id,
            project_id=payload.external_project_id,
            tool_name=proj_tool,
            args={"query": payload.content.split()[-1] if payload.content.split() else ""},
        )
        evidence_refs.append(
            {
                "evidence_id": f"project:{payload.external_project_id}:{proj_tool}",
                "source": proj_tool,
                "service": str(payload.external_project_id),
                "status": "OK",
                "summary": f"Static project analysis via {proj_tool}",
            }
        )
        if runtime_mode == "antigravity_interactive":
            instruction = (
                f"Analyze external project {payload.external_project_id} using OpsPilot MCP "
                f"(static evidence from {proj_tool}) for user question: '{payload.content[:200]}' "
                f"and submit your {lang.upper()} response to assistant run {run.id}."
            )
            run.status = "WAITING_FOR_USER"
            run.waiting_instruction = instruction
            reply_text = (
                f"Đã thu thập dữ liệu tĩnh từ dự án (`{proj_tool}`). Đang chờ **Antigravity AI** "
                "phân tích và trả lời trực tiếp cho bạn."
                if lang == "vi"
                else f"Collected static project evidence (`{proj_tool}`). Waiting for **Antigravity AI** "
                "to synthesize the analysis."
            )
            blocks.append(
                ContentBlock(
                    block_type="runtime_waiting",
                    title="Waiting for Antigravity AI",
                    data={"run_id": str(run.id), "instruction": instruction, "evidence": proj_res},
                )
            )
        else:
            reply_text = (
                f"[Static Code Analysis via `{proj_tool}`] Inspected external project "
                f"`{payload.external_project_id}` (read-only). Runtime telemetry is not inferred from "
                "source code alone."
            )
            blocks.append(
                ContentBlock(
                    block_type="evidence_refs",
                    title=f"External Project: {proj_tool}",
                    data={"analysis_scope": "STATIC_INDEX_ONLY", "result": proj_res},
                )
            )
            run.status = "COMPLETED"
    elif resolution.intent == "SYSTEM_HEALTH_CHECK":
        svc_rows = (
            (
                await session.execute(
                    select(Service).where(Service.workspace_id == conv.workspace_id).limit(5)
                )
            )
            .scalars()
            .all()
        )
        svc_names = [s.name for s in svc_rows] or ["orders-api-sandbox", "inventory-api-sandbox"]
        checks: list[dict[str, Any]] = []
        for svc_name in svc_names:
            res = await gateway.execute(
                tool_name="check_service_health",
                raw_args={"service_name": svc_name},
                context=exec_ctx,
                session=session,
            )
            ev_id = str(res.evidence[0].evidence_id) if res.evidence else f"tool:{res.tool_call_id}"
            health_val = "unavailable"
            if res.status == "SUCCESS":
                raw_st = str((res.data or {}).get("status", "")).lower()
                health_val = "healthy" if raw_st in ("ok", "healthy", "up") else "degraded"
            checks.append({"service": svc_name, "health": health_val, "status": res.status})
            evidence_refs.append(
                {
                    "evidence_id": ev_id,
                    "source": "check_service_health",
                    "service": svc_name,
                    "status": res.status,
                    "summary": health_val,
                }
            )
        if runtime_mode == "antigravity_interactive":
            instruction = (
                f"Use OpsPilot MCP `submit_assistant_response(run_id='{run.id}', content=...)` "
                f"to summarize system health in {lang.upper()} from these live checks: {checks}"
            )
            run.status = "WAITING_FOR_USER"
            run.waiting_instruction = instruction
            reply_text = (
                f"Đã thu thập tình trạng của {len(checks)} dịch vụ. Đang chờ **Antigravity AI** "
                "phân tích và trả lời cho bạn."
                if lang == "vi"
                else f"Collected health checks for {len(checks)} service(s). Waiting for **Antigravity AI** "
                "to synthesize the response."
            )
            blocks.append(
                ContentBlock(
                    block_type="runtime_waiting",
                    title="Waiting for Antigravity AI",
                    data={"run_id": str(run.id), "instruction": instruction, "checks": checks},
                )
            )
        else:
            reply_text = synthesize_system_health(lang, checks)
            blocks.append(
                ContentBlock(
                    block_type="service_health",
                    title="System Health Summary",
                    data={"checks": checks},
                )
            )
            run.status = "COMPLETED"
    elif workflow in ("READ_ONLY_TOOL", "DATABASE_DIAGNOSTIC"):
        target_svc = resolution.extracted_service or "orders-api-sandbox"
        tool_map = {
            "SERVICE_HEALTH_CHECK": "check_service_health",
            "METRICS_QUERY": "get_service_metrics",
            "LOG_ANALYSIS": "get_service_logs",
            "TRACE_ANALYSIS": "get_service_traces",
            "DEPLOYMENT_REVIEW": "get_recent_commits",
            "DATABASE_ANALYSIS": "get_slow_queries",
        }
        tool_name = tool_map.get(resolution.intent, "check_service_health")
        seq += 1
        await _append_event(
            session,
            run_id=run.id,
            workspace_id=conv.workspace_id,
            seq=seq,
            event_type="assistant.tool.started",
            payload={"tool_name": tool_name, "service": target_svc},
        )
        res = await gateway.execute(
            tool_name=tool_name,
            raw_args={"service_name": target_svc},
            context=exec_ctx,
            session=session,
        )
        ev_id = str(res.evidence[0].evidence_id) if res.evidence else f"tool:{res.tool_call_id}"
        summary_str = (
            res.evidence[0].source_ref or f"Collected {len(res.evidence)} evidence item(s)"
            if res.evidence
            else (res.error.message if res.error else f"Executed {tool_name} ({res.status})")
        )
        seq += 1
        await _append_event(
            session,
            run_id=run.id,
            workspace_id=conv.workspace_id,
            seq=seq,
            event_type="assistant.tool.completed",
            payload={"tool_name": tool_name, "status": res.status, "evidence_id": ev_id},
        )
        ev_item = {
            "evidence_id": ev_id,
            "source": tool_name,
            "service": target_svc,
            "status": res.status,
            "summary": summary_str,
        }
        evidence_refs.append(ev_item)
        if runtime_mode == "antigravity_interactive":
            instruction = (
                f"Use OpsPilot MCP `list_pending_assistant_runs`, inspect collected tool output for `{tool_name}` "
                f"on `{target_svc}` and user message '{payload.content[:200]}', "
                f"and call `submit_assistant_response(run_id='{run.id}', content=...)` in {lang.upper()}."
            )
            run.status = "WAITING_FOR_USER"
            run.waiting_instruction = instruction
            reply_text = (
                f"Đã thu thập dữ liệu `{tool_name}` cho `{target_svc}` và đang chờ **Antigravity AI** phân tích, tổng hợp câu trả lời qua MCP."
                if lang == "vi"
                else f"Collected `{tool_name}` data for `{target_svc}` and waiting for **Antigravity AI** to analyze and respond via MCP."
            )
            await _append_event(
                session,
                run_id=run.id,
                workspace_id=conv.workspace_id,
                seq=seq + 1,
                event_type="assistant.waiting_for_antigravity",
                payload={"instruction": instruction, "tool_name": tool_name, "service": target_svc},
            )
        else:
            reply_text = synthesize_tool_response(
                lang=lang,
                intent=resolution.intent,
                service=target_svc,
                status=res.status,
                data=res.data or {},
                error_msg=res.error.message if res.error else None,
            )
            run.status = "COMPLETED"
        block_type: Any = (
            "service_health"
            if tool_name == "check_service_health"
            else "metric_summary"
            if tool_name == "get_service_metrics"
            else "log_summary"
            if tool_name == "get_service_logs"
            else "evidence_refs"
        )
        blocks.append(
            ContentBlock(
                block_type=block_type,
                title=f"{target_svc}",
                data={
                    "tool": tool_name,
                    "status": res.status,
                    "summary": summary_str,
                    "output": res.data,
                },
            )
        )
    elif workflow == "LANGGRAPH_INVESTIGATION":
        target_svc = resolution.extracted_service or "orders-api-sandbox"
        if conv.active_investigation_id and resolution.intent == "INVESTIGATION_FOLLOWUP":
            inv = (
                await session.execute(
                    select(Investigation).where(
                        Investigation.id == conv.active_investigation_id,
                        Investigation.workspace_id == conv.workspace_id,
                    )
                )
            ).scalar_one_or_none()
            if inv is not None:
                reply_text = (
                    f"Active investigation `{inv.id}` for `{target_svc}` is currently `{inv.status}` "
                    f"(mode: `{inv.execution_mode}`). Open Agent Studio or Investigations to inspect "
                    "supporting evidence and RCA hypotheses."
                )
                blocks.append(
                    ContentBlock(
                        block_type="investigation_progress",
                        title=f"Investigation {inv.id}",
                        data={
                            "investigation_id": str(inv.id),
                            "status": inv.status,
                            "execution_mode": inv.execution_mode,
                            "service_name": target_svc,
                        },
                    )
                )
                run.status = "COMPLETED"
        if run.status != "COMPLETED":
            proj = (
                await session.execute(
                    select(Project).where(Project.workspace_id == conv.workspace_id).limit(1)
                )
            ).scalar_one_or_none()
            if proj is None and conv.project_id is None:
                proj = Project(
                    workspace_id=conv.workspace_id,
                    owner_id=member.user_id,
                    name="Default Project",
                )
                session.add(proj)
                await session.flush()
            inc = Incident(
                workspace_id=conv.workspace_id,
                project_id=conv.project_id or proj.id,  # type: ignore[union-attr]
                title=f"Assistant investigation: {target_svc}",
                description=payload.content[:1000],
                severity="high",
                status="open",
            )
            session.add(inc)
            await session.flush()

            inv = Investigation(
                workspace_id=conv.workspace_id,
                project_id=inc.project_id,
                service_id=inc.service_id,
                incident_id=inc.id,
                initiated_by=member.user_id,
                status="WAITING_FOR_USER"
                if runtime_mode == "antigravity_interactive"
                else "QUEUED",
                objective=payload.content[:1000],
                execution_mode=runtime_mode,
                thread_id=f"inv_{uuid4().hex}",
            )
            session.add(inv)
            await session.flush()

            if runtime_mode in (
                "antigravity_interactive",
                "antigravity_delegated",
                "codex_app_server",
            ):
                for idx, agent_id in enumerate(
                    ("metrics_agent", "log_agent", "database_agent"), start=1
                ):
                    session.add(
                        InvestigationTaskRecord(
                            workspace_id=conv.workspace_id,
                            investigation_id=inv.id,
                            task_id=f"ext_{inv.id.hex[:8]}_{idx}",
                            fingerprint=f"ext:{inv.id.hex[:8]}:{agent_id}",
                            assigned_agent_id=agent_id,
                            objective=payload.content[:500],
                            status="PENDING",
                            findings_json={"runtime_mode": runtime_mode},
                            evidence_refs=[],
                        )
                    )

            session.add(
                InvestigationEvent(
                    investigation_id=inv.id,
                    workspace_id=conv.workspace_id,
                    sequence=1,
                    event_type="investigation.created",
                    payload={
                        "incident_id": str(inc.id),
                        "execution_mode": runtime_mode,
                        "source": "assistant",
                    },
                )
            )
            conv.active_investigation_id = inv.id
            conv.resource_links_json = {
                **dict(conv.resource_links_json or {}),
                "latest_incident_id": str(inc.id),
                "latest_investigation_id": str(inv.id),
            }
            run.linked_investigation_id = inv.id

            seq += 1
            await _append_event(
                session,
                run_id=run.id,
                workspace_id=conv.workspace_id,
                seq=seq,
                event_type="assistant.investigation.created",
                payload={"incident_id": str(inc.id), "investigation_id": str(inv.id)},
            )

            if runtime_mode == "antigravity_interactive":
                instruction = (
                    f"Claim pending external tasks for investigation {inv.id} in workspace "
                    f"{conv.workspace_id} via OpsPilot MCP, run authorized read-only tools, "
                    "and submit structured findings."
                )
                run.status = "WAITING_FOR_USER"
                run.waiting_instruction = instruction
                seq += 1
                await _append_event(
                    session,
                    run_id=run.id,
                    workspace_id=conv.workspace_id,
                    seq=seq,
                    event_type="assistant.runtime.waiting",
                    payload={"investigation_id": str(inv.id), "instruction": instruction},
                )
                reply_text = (
                    f"Created incident `{inc.id}` and investigation `{inv.id}` for `{target_svc}` "
                    "in `antigravity_interactive` mode. Pending tasks are awaiting Antigravity MCP."
                )
                blocks.append(
                    ContentBlock(
                        block_type="runtime_waiting",
                        title="Waiting for Antigravity MCP",
                        data={
                            "investigation_id": str(inv.id),
                            "incident_id": str(inc.id),
                            "instruction": instruction,
                        },
                    )
                )
            else:
                run.status = "WAITING_FOR_INVESTIGATION"
                reply_text = (
                    f"Started investigation `{inv.id}` (incident `{inc.id}`) for `{target_svc}` "
                    f"in `{runtime_mode}` mode."
                )
                blocks.append(
                    ContentBlock(
                        block_type="investigation_progress",
                        title=f"Investigation {inv.id} Queued",
                        data={
                            "investigation_id": str(inv.id),
                            "incident_id": str(inc.id),
                            "status": inv.status,
                            "execution_mode": runtime_mode,
                        },
                    )
                )
    elif workflow == "REMEDIATION_HANDOFF":
        pending = (
            (
                await session.execute(
                    select(RemediationApprovalRecord)
                    .where(
                        RemediationApprovalRecord.workspace_id == conv.workspace_id,
                        RemediationApprovalRecord.status == "PENDING",
                    )
                    .limit(5)
                )
            )
            .scalars()
            .all()
        )
        reply_text = (
            f"Found {len(pending)} pending remediation approval(s). "
            "Mutations always require explicit independent approval via the Approvals workflow "
            "(chat messages alone never authorize execution)."
        )
        blocks.append(
            ContentBlock(
                block_type="approval_request",
                title="Pending Remediation Approvals",
                data={
                    "pending_count": len(pending),
                    "approvals": [
                        {
                            "id": str(a.id),
                            "approval_id": a.approval_id,
                            "plan_id": a.plan_id,
                            "plan_version": a.plan_version,
                            "status": a.status,
                        }
                        for a in pending
                    ],
                },
            )
        )
        run.status = "WAITING_FOR_APPROVAL" if pending else "COMPLETED"
    elif workflow == "MEMORY_LOOKUP":
        mems = bounded_ctx["verified_operational_memory"]
        reply_text = (
            f"Found {len(mems)} verified operational memory record(s) for this workspace."
            if mems
            else "No matching verified operational memory records found yet."
        )
        blocks.append(
            ContentBlock(
                block_type="text",
                title="Verified Operational Memory",
                data={"records": mems},
            )
        )
        run.status = "COMPLETED"
    else:
        if runtime_mode == "antigravity_interactive":
            instruction = (
                f"Respond in {lang.upper()} using Antigravity AI reasoning to user message: "
                f"'{payload.content[:240]}' for assistant run {run.id} (workspace {conv.workspace_id})."
            )
            run.status = "WAITING_FOR_USER"
            run.waiting_instruction = instruction
            reply_text = (
                "Yêu cầu này cần suy luận ngữ nghĩa từ **Antigravity AI**. Vui lòng thực thi hướng dẫn "
                "bên dưới trong Antigravity IDE để nhận câu trả lời từ AI."
                if lang == "vi"
                else "This request requires **Antigravity AI** reasoning. Use the instruction below "
                "in Antigravity IDE to generate the AI response."
            )
            blocks.append(
                ContentBlock(
                    block_type="runtime_waiting",
                    title="Waiting for Antigravity AI",
                    data={"run_id": str(run.id), "instruction": instruction},
                )
            )
        else:
            reply_text = (
                "Tôi chưa rõ yêu cầu cụ thể của bạn (đang ở chế độ kiểm thử ngoại tuyến). "
                "Hãy chọn chế độ **AI tương tác (Antigravity)** để trò chuyện tự nhiên bằng AI thật, "
                "hoặc hỏi tôi kiểm tra sức khỏe hệ thống, triển khai gần đây, database, hay điều tra sự cố."
                if lang == "vi"
                else "I am in offline test mode and did not match a specific diagnostic workflow. "
                "Switch to **Interactive AI (Antigravity)** for full AI reasoning, or ask to check "
                "system health, deployments, database, or investigate an incident."
            )
            blocks.append(
                ContentBlock(
                    block_type="text",
                    title="Assistant Guidance",
                    data={"intent": resolution.intent, "provenance": resolution.provenance},
                )
            )
            run.status = "COMPLETED"

    if run.status in (
        "COMPLETED",
        "WAITING_FOR_USER",
        "WAITING_FOR_INVESTIGATION",
        "WAITING_FOR_APPROVAL",
    ):
        if run.status == "COMPLETED":
            run.completed_at = datetime.now(UTC)

    assistant_msg = ConversationMessageRecord(
        conversation_id=conv.id,
        workspace_id=conv.workspace_id,
        role="assistant",
        content=reply_text,
        content_blocks_json=[b.model_dump(mode="json") for b in blocks],
        evidence_refs_json=evidence_refs,
        run_id=run.id,
    )
    session.add(assistant_msg)

    seq += 1
    await _append_event(
        session,
        run_id=run.id,
        workspace_id=conv.workspace_id,
        seq=seq,
        event_type="assistant.message.completed",
        payload={"message_id": str(assistant_msg.id), "status": run.status},
    )
    await record_audit_log(
        session,
        workspace_id=conv.workspace_id,
        actor_id=member.user_id,
        action="assistant.message.processed",
        target_type="assistant_run",
        target_id=str(run.id),
        metadata={"intent": resolution.intent, "workflow": workflow, "status": run.status},
    )
    await session.commit()
    await session.refresh(user_msg)
    await session.refresh(assistant_msg)
    await session.refresh(run)

    # Enqueue deterministic_test / litellm investigation after commit
    if (
        workflow == "LANGGRAPH_INVESTIGATION"
        and run.linked_investigation_id is not None
        and runtime_mode in ("deterministic_test", "litellm")
        and run.status == "WAITING_FOR_INVESTIGATION"
    ):
        try:
            from app.workers.investigation_worker import enqueue_investigation

            await enqueue_investigation(run.linked_investigation_id)
        except Exception as exc:
            structlog.get_logger("opspilot.assistant").warning(
                "enqueue_investigation_failed", error=type(exc).__name__
            )

    return SendMessageResponse(
        user_message=to_message_out(user_msg),
        assistant_message=to_message_out(assistant_msg),
        run=to_run_out(run),
    )


async def cancel_assistant_run(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    run_id: UUID,
    user_id: UUID,
    role_name: str,
) -> AssistantRunResponse:
    run = (
        await session.execute(
            select(AssistantRunRecord).where(
                AssistantRunRecord.id == run_id,
                AssistantRunRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if run is None:
        raise NotFoundError("Assistant run not found")
    if run.user_id != user_id and role_name != "admin":
        raise ForbiddenError("Cannot cancel another user's run")
    if run.status not in ("COMPLETED", "FAILED", "CANCELLED"):
        run.status = "CANCELLED"
        run.completed_at = datetime.now(UTC)
        await _append_event(
            session,
            run_id=run.id,
            workspace_id=workspace_id,
            seq=int(uuid4().int % 100000) + 100,
            event_type="assistant.run.cancelled",
            payload={"run_id": str(run.id)},
        )
        await session.commit()
        await session.refresh(run)
    return to_run_out(run)


async def submit_external_assistant_response(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    run_id: UUID,
    user_id: UUID,
    role_name: str,
    content: str,
    provenance: str = "REAL_EXTERNAL_AGENT_REASONING",
) -> MessageResponse:
    """Persist a real AI-synthesized response from Antigravity/external runtime for a waiting run."""
    run = (
        await session.execute(
            select(AssistantRunRecord).where(
                AssistantRunRecord.id == run_id,
                AssistantRunRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if run is None:
        raise NotFoundError("Assistant run not found")
    if run.user_id != user_id and role_name != "admin":
        raise ForbiddenError("Cannot submit response for another user's run")

    msg = ConversationMessageRecord(
        conversation_id=run.conversation_id,
        workspace_id=workspace_id,
        role="assistant",
        content=content.strip(),
        content_blocks_json=[
            {
                "block_type": "text",
                "title": "Antigravity AI Response",
                "data": {"reasoning_provenance": provenance},
            }
        ],
        evidence_refs_json=[],
        run_id=run.id,
    )
    session.add(msg)
    run.status = "COMPLETED"
    run.completed_at = datetime.now(UTC)
    await _append_event(
        session,
        run_id=run.id,
        workspace_id=workspace_id,
        seq=int(uuid4().int % 100000) + 200,
        event_type="assistant.message.completed",
        payload={"provenance": provenance, "status": "COMPLETED"},
    )
    await session.commit()
    await session.refresh(msg)
    return to_message_out(msg)
