"""Workspace-scoped REST & SSE APIs for Phase 13 Conversational AI Assistant."""

import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.contracts import (
    AssistantRunResponse,
    ConversationResponse,
    CreateConversationRequest,
    MessageResponse,
    SendMessageRequest,
    SendMessageResponse,
    UpdateConversationRequest,
)
from app.assistant.service import (
    cancel_assistant_run,
    create_conversation,
    delete_conversation,
    get_owned_conversation,
    list_conversations,
    send_message,
    submit_external_assistant_response,
    to_message_out,
    to_run_out,
    update_conversation,
)
from app.core.deps import require_workspace_role
from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.models import (
    AssistantEventRecord,
    AssistantRunRecord,
    ConversationMessageRecord,
    WorkspaceMember,
)
from app.db.session import get_db_session

router = APIRouter(prefix="/workspaces/{workspace_id}/assistant", tags=["assistant"])


@router.post("/conversations", response_model=ConversationResponse)
async def api_create_conversation(
    workspace_id: UUID,
    payload: CreateConversationRequest,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ConversationResponse:
    """Create a durable workspace-scoped conversation."""
    return await create_conversation(
        session, workspace_id=workspace_id, member=member, payload=payload
    )


@router.get("/conversations", response_model=list[ConversationResponse])
async def api_list_conversations(
    workspace_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    include_archived: Annotated[bool, Query()] = False,
) -> list[ConversationResponse]:
    """List conversations owned by the authenticated user in this workspace."""
    return await list_conversations(
        session,
        workspace_id=workspace_id,
        user_id=member.user_id,
        include_archived=include_archived,
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationResponse)
async def api_update_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    payload: UpdateConversationRequest,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ConversationResponse:
    """Rename, archive, or update context on an owned conversation."""
    conv = await get_owned_conversation(
        session,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        user_id=member.user_id,
        role_name=member.role.name,
    )
    return await update_conversation(session, conv=conv, payload=payload)


@router.delete("/conversations/{conversation_id}")
async def api_delete_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, str]:
    """Delete an owned conversation."""
    conv = await get_owned_conversation(
        session,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        user_id=member.user_id,
        role_name=member.role.name,
    )
    await delete_conversation(session, conv=conv, actor_id=member.user_id)
    return {"status": "deleted"}


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageResponse])
async def api_list_messages(
    workspace_id: UUID,
    conversation_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[MessageResponse]:
    """List persisted messages for an owned conversation."""
    conv = await get_owned_conversation(
        session,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        user_id=member.user_id,
        role_name=member.role.name,
    )
    rows = (
        (
            await session.execute(
                select(ConversationMessageRecord)
                .where(ConversationMessageRecord.conversation_id == conv.id)
                .order_by(ConversationMessageRecord.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [to_message_out(r) for r in rows]


@router.post("/conversations/{conversation_id}/messages", response_model=SendMessageResponse)
async def api_send_message(
    workspace_id: UUID,
    conversation_id: UUID,
    payload: SendMessageRequest,
    request: Request,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SendMessageResponse:
    """Submit a conversational message (idempotent when idempotency_key is provided)."""
    conv = await get_owned_conversation(
        session,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        user_id=member.user_id,
        role_name=member.role.name,
    )
    req_id = getattr(request.state, "request_id", str(uuid4()))
    return await send_message(
        session,
        conv=conv,
        member=member,
        payload=payload,
        request_id=req_id,
    )


@router.get("/runs/{run_id}", response_model=AssistantRunResponse)
async def api_get_run(
    workspace_id: UUID,
    run_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AssistantRunResponse:
    """Get AssistantRun status."""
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
    if run.user_id != member.user_id and member.role.name != "admin":
        raise ForbiddenError("Cannot access another user's run")
    return to_run_out(run)


@router.post("/runs/{run_id}/cancel", response_model=AssistantRunResponse)
async def api_cancel_run(
    workspace_id: UUID,
    run_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AssistantRunResponse:
    """Cancel an active AssistantRun."""
    return await cancel_assistant_run(
        session,
        workspace_id=workspace_id,
        run_id=run_id,
        user_id=member.user_id,
        role_name=member.role.name,
    )


@router.post("/runs/{run_id}/submit-response", response_model=MessageResponse)
async def api_submit_external_response(
    workspace_id: UUID,
    run_id: UUID,
    payload: SendMessageRequest,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MessageResponse:
    """Submit a real AI-synthesized response from Antigravity/external runtime for a waiting run."""
    return await submit_external_assistant_response(
        session,
        workspace_id=workspace_id,
        run_id=run_id,
        user_id=member.user_id,
        role_name=member.role.name,
        content=payload.content,
    )


@router.get("/runs/{run_id}/events")
async def api_stream_run_events(
    workspace_id: UUID,
    run_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
) -> StreamingResponse:
    """Authenticated SSE stream for AssistantRun events with Last-Event-ID recovery."""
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
    if run.user_id != member.user_id and member.role.name != "admin":
        raise ForbiddenError("Cannot stream another user's run")

    min_seq = int(last_event_id) if (last_event_id and last_event_id.isdigit()) else 0
    events = (
        (
            await session.execute(
                select(AssistantEventRecord)
                .where(
                    AssistantEventRecord.run_id == run_id,
                    AssistantEventRecord.seq > min_seq,
                )
                .order_by(AssistantEventRecord.seq.asc())
            )
        )
        .scalars()
        .all()
    )

    async def _gen() -> AsyncIterator[str]:
        for ev in events:
            data = json.dumps(
                {
                    "seq": ev.seq,
                    "event_type": ev.event_type,
                    "payload": ev.payload_json,
                    "created_at": ev.created_at.isoformat(),
                }
            )
            yield f"id: {ev.seq}\nevent: {ev.event_type}\ndata: {data}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")
