"""Service layer and 13 project-scoped read-only tools for External Projects."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.db.models import (
    ExternalProjectFileRecord,
    ExternalProjectRecord,
    ProjectConnectorSessionRecord,
)
from app.projects.contracts import (
    ConnectorHeartbeatRequest,
    ExternalProjectResponse,
    ProjectConnectorSessionResponse,
    RegisterExternalProjectRequest,
    SyncExternalProjectPayload,
)
from app.projects.security import redact_sensitive_content, validate_authorized_path
from app.services.observability_service import record_audit_log


def to_external_project_out(row: ExternalProjectRecord) -> ExternalProjectResponse:
    return ExternalProjectResponse(
        id=row.id,
        workspace_id=row.workspace_id,
        name=row.name,
        connection_type=row.connection_type,
        root_path=row.root_path,
        status=row.status,
        read_only=row.read_only,
        consent_granted=row.consent_granted,
        detected_stack=dict(row.detected_stack_json or {}),
        git_summary=dict(row.git_summary_json or {}),
        telemetry_config=dict(row.telemetry_config_json or {}),
        last_synced_at=row.last_synced_at,
        created_at=row.created_at,
    )


def to_connector_out(row: ProjectConnectorSessionRecord) -> ProjectConnectorSessionResponse:
    return ProjectConnectorSessionResponse(
        id=row.id,
        workspace_id=row.workspace_id,
        holder_id=row.holder_id,
        host_os=row.host_os,
        status=row.status,
        allowed_roots=list(row.allowed_roots_json or []),
        last_heartbeat_at=row.last_heartbeat_at,
    )


async def register_external_project(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    actor_id: UUID,
    payload: RegisterExternalProjectRequest,
) -> ExternalProjectResponse:
    if payload.connection_type == "remote_git_unsupported":
        raise ConflictError(
            "UNSUPPORTED_CONNECTION_TYPE: Use local_directory or local_git via Local Project Connector."
        )
    if not payload.read_only:
        raise ForbiddenError("External projects must be read_only=true by default.")
    if not payload.consent_granted:
        raise ConflictError(
            "USER_CONSENT_REQUIRED: Confirm read-only access and external AI excerpt processing."
        )

    row = ExternalProjectRecord(
        workspace_id=workspace_id,
        name=payload.name.strip(),
        connection_type=payload.connection_type,
        root_path=payload.root_path.strip(),
        status="PENDING_SYNC",
        read_only=True,
        consent_granted=True,
        telemetry_config_json=payload.telemetry_config,
        created_by=actor_id,
    )
    session.add(row)
    await session.flush()
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="external_project.registered",
        target_type="external_project",
        target_id=str(row.id),
        metadata={"name": row.name, "connection_type": row.connection_type},
    )
    await session.commit()
    await session.refresh(row)
    return to_external_project_out(row)


async def sync_external_project(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    project_id: UUID,
    actor_id: UUID,
    payload: SyncExternalProjectPayload,
) -> ExternalProjectResponse:
    proj = (
        await session.execute(
            select(ExternalProjectRecord).where(
                ExternalProjectRecord.id == project_id,
                ExternalProjectRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if proj is None:
        raise NotFoundError("External project not found")
    if proj.status == "REVOKED":
        raise ForbiddenError("External project permissions have been revoked")

    await session.execute(
        delete(ExternalProjectFileRecord).where(
            ExternalProjectFileRecord.external_project_id == proj.id
        )
    )
    for f in payload.files[:250]:
        rel = str(f.get("relative_path", ""))
        try:
            validate_authorized_path(Path("."), rel)
        except ValueError:
            continue
        session.add(
            ExternalProjectFileRecord(
                external_project_id=proj.id,
                workspace_id=workspace_id,
                relative_path=rel,
                language=str(f.get("language", "text"))[:48],
                sha256_hash=str(f.get("sha256_hash", ""))[:64],
                size_bytes=int(f.get("size_bytes", 0)),
                symbols_json=list(f.get("symbols", []))[:40],
                redacted_content=redact_sensitive_content(str(f.get("redacted_content", "")))[
                    :16_000
                ],
            )
        )

    proj.detected_stack_json = payload.detected_stack
    proj.git_summary_json = payload.git_summary
    proj.status = "CONNECTED"
    proj.last_synced_at = datetime.now(UTC)

    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="external_project.synced",
        target_type="external_project",
        target_id=str(proj.id),
        metadata={"file_count": len(payload.files)},
    )
    await session.commit()
    await session.refresh(proj)
    return to_external_project_out(proj)


async def disconnect_external_project(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    project_id: UUID,
    actor_id: UUID,
) -> ExternalProjectResponse:
    proj = (
        await session.execute(
            select(ExternalProjectRecord).where(
                ExternalProjectRecord.id == project_id,
                ExternalProjectRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if proj is None:
        raise NotFoundError("External project not found")

    proj.status = "REVOKED"
    await session.execute(
        delete(ExternalProjectFileRecord).where(
            ExternalProjectFileRecord.external_project_id == proj.id
        )
    )
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="external_project.revoked",
        target_type="external_project",
        target_id=str(proj.id),
    )
    await session.commit()
    await session.refresh(proj)
    return to_external_project_out(proj)


async def record_connector_heartbeat(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    payload: ConnectorHeartbeatRequest,
) -> ProjectConnectorSessionResponse:
    row = (
        await session.execute(
            select(ProjectConnectorSessionRecord).where(
                ProjectConnectorSessionRecord.workspace_id == workspace_id,
                ProjectConnectorSessionRecord.holder_id == payload.holder_id,
            )
        )
    ).scalar_one_or_none()
    now = datetime.now(UTC)
    if row is None:
        row = ProjectConnectorSessionRecord(
            workspace_id=workspace_id,
            holder_id=payload.holder_id,
            host_os=payload.host_os,
            status="CONNECTED",
            allowed_roots_json=payload.allowed_roots,
            last_heartbeat_at=now,
        )
        session.add(row)
    else:
        row.status = "CONNECTED"
        row.allowed_roots_json = payload.allowed_roots
        row.last_heartbeat_at = now
    await session.commit()
    await session.refresh(row)
    return to_connector_out(row)


async def execute_project_tool(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    project_id: UUID,
    tool_name: str,
    args: dict[str, Any],
) -> dict[str, Any]:
    """Execute one of the 13 project-scoped read-only tools against the authorized index."""
    proj = (
        await session.execute(
            select(ExternalProjectRecord).where(
                ExternalProjectRecord.id == project_id,
                ExternalProjectRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if proj is None:
        raise NotFoundError("External project not found")
    if proj.status in ("DISCONNECTED", "REVOKED"):
        raise ForbiddenError("External project is disconnected or permissions were revoked")

    files = (
        (
            await session.execute(
                select(ExternalProjectFileRecord).where(
                    ExternalProjectFileRecord.external_project_id == proj.id
                )
            )
        )
        .scalars()
        .all()
    )

    if tool_name == "get_project_overview":
        return {
            "tool": tool_name,
            "project_name": proj.name,
            "status": proj.status,
            "read_only": proj.read_only,
            "detected_stack": proj.detected_stack_json,
            "analysis_scope": "STATIC_INDEX_ONLY",
        }
    if tool_name in ("list_project_files", "get_project_structure"):
        limit = min(100, int(args.get("limit", 50)))
        return {
            "tool": tool_name,
            "total_indexed": len(files),
            "files": [
                {"path": f.relative_path, "language": f.language, "size_bytes": f.size_bytes}
                for f in files[:limit]
            ],
        }
    if tool_name == "read_project_file":
        rel = str(args.get("path", ""))
        validate_authorized_path(Path("."), rel)
        match = next((f for f in files if f.relative_path == rel), None)
        if match is None:
            raise NotFoundError(f"Indexed file not found: {rel}")
        return {
            "tool": tool_name,
            "path": match.relative_path,
            "language": match.language,
            "sha256": match.sha256_hash,
            "content": match.redacted_content[:8000],
        }
    if tool_name in ("search_project_code", "find_symbol_references"):
        query = str(args.get("query", "")).lower().strip()
        hits: list[dict[str, Any]] = []
        for f in files:
            if not query:
                continue
            in_sym = any(query in s.lower() for s in (f.symbols_json or []))
            in_txt = query in f.redacted_content.lower()
            if in_sym or in_txt:
                hits.append(
                    {
                        "path": f.relative_path,
                        "language": f.language,
                        "matched_symbols": [
                            s for s in (f.symbols_json or []) if query in s.lower()
                        ],
                    }
                )
        return {"tool": tool_name, "query": query, "matches": hits[:25]}
    if tool_name == "get_dependency_manifest":
        manifests = (proj.detected_stack_json or {}).get("manifests", [])
        return {"tool": tool_name, "manifests": manifests}
    if tool_name in ("get_project_git_status", "get_project_git_history", "get_project_git_diff"):
        return {"tool": tool_name, "git_summary": proj.git_summary_json}
    if tool_name == "discover_api_routes":
        return {
            "tool": tool_name,
            "api_routes": (proj.detected_stack_json or {}).get("api_routes", []),
        }
    if tool_name == "get_project_test_structure":
        return {
            "tool": tool_name,
            "test_directories": (proj.detected_stack_json or {}).get("test_directories", []),
        }
    if tool_name == "get_project_configuration_summary":
        return {
            "tool": tool_name,
            "telemetry_config": proj.telemetry_config_json,
            "manifests": (proj.detected_stack_json or {}).get("manifests", []),
            "note": "Sensitive files (.env, keys, tokens) are excluded by policy.",
        }

    raise NotFoundError(f"Unsupported project tool: {tool_name}")
