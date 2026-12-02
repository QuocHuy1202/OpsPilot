"""Centralized ToolExecutionGateway enforcing policy, budgets, timeouts, and persistence."""

import asyncio
import json
import time
from datetime import UTC
from typing import Any
from uuid import UUID, uuid4

from opentelemetry import trace
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.redaction import redact_dict
from app.db.models import Project, Service, ToolCall
from app.observability.metrics import (
    TOOL_AUTH_FAILURES_TOTAL,
    TOOL_BUDGET_REJECTIONS_TOTAL,
    TOOL_DURATION_SECONDS,
    TOOL_INVOCATIONS_TOTAL,
    TOOL_RETRIES_TOTAL,
    TOOL_TRUNCATIONS_TOTAL,
)
from app.services.observability_service import record_audit_log
from app.tools.contracts import (
    ExecutionContext,
    ProviderFailureError,
    ProviderOutput,
    ToolDefinition,
    ToolError,
    ToolResultEnvelope,
    ToolStatus,
    utc_now,
)
from app.tools.registry import ToolRegistry, UnknownToolError

_TRACER = trace.get_tracer("opspilot.tools.gateway")


class ToolExecutionGateway:
    """Single authoritative execution path for REST, MCP, and LiteLLM tool calls."""

    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry
        settings = get_settings()
        self._semaphore = asyncio.Semaphore(settings.tool_max_concurrency)

    async def execute(
        self,
        *,
        tool_name: str,
        raw_args: dict[str, Any],
        context: ExecutionContext,
        session: AsyncSession,
    ) -> ToolResultEnvelope:
        """Execute a tool through the controlled lifecycle and persist metadata."""
        started_at = utc_now()
        t0 = time.perf_counter()
        tool_call_id = uuid4()

        # 1. Resolve tool
        try:
            tool = self._registry.resolve(tool_name)
        except UnknownToolError:
            return await self._finalize(
                session=session,
                tool_call_id=tool_call_id,
                tool_name=tool_name,
                tool_version="0.0.0",
                status="INVALID_INPUT",
                raw_args=raw_args,
                context=context,
                started_at=started_at,
                t0=t0,
                error=ToolError(
                    code="UNKNOWN_TOOL", message=f"Tool '{tool_name}' is not registered"
                ),
                source="gateway",
            )

        if not tool.enabled:
            return await self._finalize(
                session=session,
                tool_call_id=tool_call_id,
                tool_name=tool.name,
                tool_version=tool.version,
                status="UNAVAILABLE",
                raw_args=raw_args,
                context=context,
                started_at=started_at,
                t0=t0,
                error=ToolError(code="TOOL_DISABLED", message=f"Tool '{tool.name}' is disabled"),
                source="gateway",
            )

        # 2. Validate input schema
        with _TRACER.start_as_current_span("tool.validate"):
            try:
                validated_args = tool.input_schema.model_validate(raw_args)
            except ValidationError as exc:
                return await self._finalize(
                    session=session,
                    tool_call_id=tool_call_id,
                    tool_name=tool.name,
                    tool_version=tool.version,
                    status="INVALID_INPUT",
                    raw_args=raw_args,
                    context=context,
                    started_at=started_at,
                    t0=t0,
                    error=ToolError(
                        code="INVALID_INPUT",
                        message=f"Input validation failed: {exc.errors()[0]['msg']}",
                    ),
                    source="gateway",
                )

        # 3. Authorize & enforce policy
        with _TRACER.start_as_current_span("tool.authorize"):
            auth_error = await self._authorize(tool=tool, context=context, session=session)
            if auth_error is not None:
                status_val, err = auth_error
                TOOL_AUTH_FAILURES_TOTAL.labels(tool_name=tool.name, reason=err.code).inc()
                return await self._finalize(
                    session=session,
                    tool_call_id=tool_call_id,
                    tool_name=tool.name,
                    tool_version=tool.version,
                    status=status_val,
                    raw_args=raw_args,
                    context=context,
                    started_at=started_at,
                    t0=t0,
                    error=err,
                    source="policy",
                )

        # 4. Budget & deadline check
        if context.remaining_budget_calls <= 0:
            TOOL_BUDGET_REJECTIONS_TOTAL.labels(tool_name=tool.name).inc()
            return await self._finalize(
                session=session,
                tool_call_id=tool_call_id,
                tool_name=tool.name,
                tool_version=tool.version,
                status="BUDGET_EXCEEDED",
                raw_args=raw_args,
                context=context,
                started_at=started_at,
                t0=t0,
                error=ToolError(code="BUDGET_EXCEEDED", message="Execution call budget exhausted"),
                source="policy",
            )

        if context.deadline_utc is not None:
            dl = (
                context.deadline_utc.replace(tzinfo=UTC)
                if context.deadline_utc.tzinfo is None
                else context.deadline_utc
            )
            if utc_now() >= dl:
                return await self._finalize(
                    session=session,
                    tool_call_id=tool_call_id,
                    tool_name=tool.name,
                    tool_version=tool.version,
                    status="TIMEOUT",
                    raw_args=raw_args,
                    context=context,
                    started_at=started_at,
                    t0=t0,
                    error=ToolError(
                        code="DEADLINE_EXCEEDED", message="Execution deadline exceeded"
                    ),
                    source="policy",
                )

        # 5. Execute with concurrency limit, timeout, and bounded retries for transient errors
        retry_count = 0
        output: ProviderOutput | None = None
        last_status: ToolStatus = "EXECUTION_ERROR"
        last_error: ToolError | None = None

        max_attempts = (
            1 + tool.retry_policy.max_retries
            if tool.side_effect_class in ("none", "read_probe")
            else 1
        )

        async with self._semaphore:
            for attempt in range(max_attempts):
                if attempt > 0:
                    retry_count += 1
                    TOOL_RETRIES_TOTAL.labels(tool_name=tool.name).inc()
                    await asyncio.sleep(tool.retry_policy.backoff_seconds * attempt)

                with _TRACER.start_as_current_span("tool.provider_invoke") as span:
                    span.set_attribute("tool.name", tool.name)
                    span.set_attribute("tool.attempt", attempt + 1)
                    try:
                        output = await asyncio.wait_for(
                            tool.handler(validated_args, context),
                            timeout=tool.timeout_seconds,
                        )
                        last_error = None
                        break
                    except asyncio.CancelledError:
                        last_status = "CANCELLED"
                        last_error = ToolError(code="CANCELLED", message="Tool execution cancelled")
                        break
                    except TimeoutError:
                        last_status = "TIMEOUT"
                        last_error = ToolError(
                            code="TIMEOUT",
                            message=f"Tool '{tool.name}' timed out after {tool.timeout_seconds}s",
                            retryable=True,
                        )
                    except ProviderFailureError as exc:
                        last_status = exc.status
                        last_error = ToolError(
                            code=exc.code,
                            message=exc.message,
                            retryable=exc.status in tool.retry_policy.retryable_statuses,
                        )
                    except Exception as exc:
                        last_status = "EXECUTION_ERROR"
                        last_error = ToolError(
                            code="EXECUTION_ERROR",
                            message=f"Tool execution error: {type(exc).__name__}",
                            retryable=False,
                        )

                if last_status not in tool.retry_policy.retryable_statuses:
                    break

        if output is None:
            return await self._finalize(
                session=session,
                tool_call_id=tool_call_id,
                tool_name=tool.name,
                tool_version=tool.version,
                status=last_status,
                raw_args=raw_args,
                context=context,
                started_at=started_at,
                t0=t0,
                error=last_error or ToolError(code="EXECUTION_ERROR", message="Execution failed"),
                source="provider",
                retry_count=retry_count,
            )

        # 6. Normalize, redact, and enforce output size cap
        with _TRACER.start_as_current_span("tool.normalize"):
            sanitized_data = redact_dict(output.data)
            truncated = False
            encoded = json.dumps(sanitized_data, default=str)
            if len(encoded.encode("utf-8")) > tool.max_output_bytes:
                truncated = True
                TOOL_TRUNCATIONS_TOTAL.labels(tool_name=tool.name).inc()
                sanitized_data = {
                    "truncated_preview": encoded[: max(512, tool.max_output_bytes // 2)],
                    "note": f"Output exceeded {tool.max_output_bytes} bytes and was truncated",
                }
                output.warnings.append(f"Output truncated at {tool.max_output_bytes} byte limit")

            final_status: ToolStatus = "PARTIAL_SUCCESS" if output.partial else "SUCCESS"

        return await self._finalize(
            session=session,
            tool_call_id=tool_call_id,
            tool_name=tool.name,
            tool_version=tool.version,
            status=final_status,
            raw_args=raw_args,
            context=context,
            started_at=started_at,
            t0=t0,
            data=sanitized_data,
            evidence=output.evidence,
            warnings=output.warnings,
            truncated=truncated,
            pagination=output.pagination,
            source=output.source or tool.category,
            retry_count=retry_count,
        )

    async def _authorize(
        self,
        *,
        tool: ToolDefinition,
        context: ExecutionContext,
        session: AsyncSession,
    ) -> tuple[ToolStatus, ToolError] | None:
        if tool.risk_class != "read_only":
            return (
                "FORBIDDEN",
                ToolError(
                    code="MUTATION_FORBIDDEN",
                    message="Only read_only investigation tools are permitted in Phase 3",
                ),
            )
        if context.role not in tool.required_permissions:
            return (
                "FORBIDDEN",
                ToolError(
                    code="FORBIDDEN",
                    message=f"Role '{context.role}' cannot invoke '{tool.name}'",
                ),
            )

        if context.project_id is not None:
            proj = (
                await session.execute(
                    select(Project).where(
                        Project.id == context.project_id,
                        Project.workspace_id == context.workspace_id,
                    )
                )
            ).scalar_one_or_none()
            if proj is None:
                return (
                    "FORBIDDEN",
                    ToolError(
                        code="PROJECT_OUT_OF_SCOPE",
                        message="Project does not belong to the authenticated workspace",
                    ),
                )

        if context.service_id is not None:
            svc = (
                await session.execute(
                    select(Service).where(
                        Service.id == context.service_id,
                        Service.workspace_id == context.workspace_id,
                    )
                )
            ).scalar_one_or_none()
            if svc is None:
                return (
                    "FORBIDDEN",
                    ToolError(
                        code="SERVICE_OUT_OF_SCOPE",
                        message="Service does not belong to the authenticated workspace",
                    ),
                )

        return None

    async def _finalize(
        self,
        *,
        session: AsyncSession,
        tool_call_id: UUID,
        tool_name: str,
        tool_version: str,
        status: ToolStatus,
        raw_args: dict[str, Any],
        context: ExecutionContext,
        started_at: Any,
        t0: float,
        source: str,
        data: dict[str, Any] | None = None,
        evidence: list[Any] | None = None,
        error: ToolError | None = None,
        warnings: list[str] | None = None,
        truncated: bool = False,
        pagination: dict[str, Any] | None = None,
        retry_count: int = 0,
    ) -> ToolResultEnvelope:
        completed_at = utc_now()
        elapsed = time.perf_counter() - t0
        duration_ms = int(round(elapsed * 1000))

        TOOL_INVOCATIONS_TOTAL.labels(tool_name=tool_name, status=status).inc()
        TOOL_DURATION_SECONDS.labels(tool_name=tool_name).observe(elapsed)

        ev_list = evidence or []
        ev_refs = [ev.evidence_id for ev in ev_list]
        safe_args = redact_dict(raw_args)
        summary_payload = {
            "source": source,
            "evidence_count": len(ev_list),
            "warnings": warnings or [],
        }

        with _TRACER.start_as_current_span("tool.persist"):
            try:
                record = ToolCall(
                    id=tool_call_id,
                    run_id=context.agent_run_id,
                    workspace_id=context.workspace_id,
                    project_id=context.project_id,
                    service_id=context.service_id,
                    incident_id=context.incident_id,
                    caller_id=context.user_id,
                    tool_name=tool_name,
                    tool_version=tool_version,
                    execution_source=context.execution_source,
                    args_redacted=safe_args,
                    output_summary=summary_payload,
                    status=status,
                    error_code=error.code if error else None,
                    error_message=error.message if error else None,
                    evidence_refs=ev_refs,
                    retry_count=retry_count,
                    truncated=truncated,
                    request_id=context.request_id,
                    trace_id=context.trace_id,
                    duration_ms=duration_ms,
                    started_at=started_at,
                    completed_at=completed_at,
                )
                session.add(record)
                await session.flush()

                await record_audit_log(
                    session,
                    workspace_id=context.workspace_id,
                    actor_id=context.user_id,
                    action=f"tool.{context.execution_source}.{status.lower()}",
                    target_type="tool",
                    target_id=tool_name,
                    metadata={
                        "tool_call_id": str(tool_call_id),
                        "status": status,
                        "duration_ms": duration_ms,
                    },
                )
            except Exception as exc:
                # Never fabricate success if persistence fails
                if status == "SUCCESS":
                    status = "EXECUTION_ERROR"
                    error = ToolError(
                        code="PERSISTENCE_ERROR",
                        message=f"Failed to persist tool execution: {type(exc).__name__}",
                    )

        return ToolResultEnvelope(
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            tool_version=tool_version,
            status=status,
            data=data or {},
            evidence=ev_list,
            error=error,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=duration_ms,
            source=source,
            warnings=warnings or [],
            truncated=truncated,
            pagination=pagination,
        )
