"""Unit tests for ToolRegistry, ToolExecutionGateway, and LiteLLM tool adapter."""

import asyncio
from uuid import uuid4

import pytest
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.tool_adapter import execute_litellm_tool_call, to_litellm_tools
from app.tools.catalog import get_tool_registry
from app.tools.contracts import (
    ExecutionContext,
    ProviderFailureError,
    ProviderOutput,
    RetryPolicy,
    ToolDefinition,
)
from app.tools.gateway import ToolExecutionGateway
from app.tools.registry import DuplicateToolError, ToolRegistry


class _EchoInput(BaseModel):
    msg: str = "hi"


def _make_ctx(role: str = "investigator", budget: int = 10) -> ExecutionContext:
    return ExecutionContext(
        user_id=uuid4(),
        workspace_id=uuid4(),
        role=role,
        request_id="req-test-1",
        remaining_budget_calls=budget,
    )


def test_registry_and_litellm_schema_conversion() -> None:
    """Catalog has 20 read-only tools; duplicate registration fails; LiteLLM adapter filters by role."""
    reg = get_tool_registry()
    all_tools = reg.list_tools()
    assert len(all_tools) == 20

    viewer_schemas = to_litellm_tools(reg, role="viewer")
    inv_schemas = to_litellm_tools(reg, role="investigator")
    assert len(inv_schemas) == 20
    assert len(viewer_schemas) < len(inv_schemas)

    for schema in inv_schemas:
        assert schema["type"] == "function"
        fn = schema["function"]
        assert "ground_truth" not in fn["description"].lower()

    with pytest.raises(DuplicateToolError):
        reg.register(all_tools[0])


async def test_gateway_retries_timeout_truncates_and_enforces_budget(
    db_session: AsyncSession,
) -> None:
    """Gateway retries transient failures, truncates oversized output, and enforces budget."""
    attempts = 0

    async def flaky_handler(_args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ProviderFailureError(status="UNAVAILABLE", code="TMP", message="transient")
        return ProviderOutput(
            data={"secret": "sk-1234567890abcdef12345", "big": "x" * 5000},
            source="unit-test",
        )

    reg = ToolRegistry()
    reg.register(
        ToolDefinition(
            name="flaky_tool",
            version="1.0.0",
            description="Test tool",
            category="service",
            input_schema=_EchoInput,
            output_schema=None,
            required_permissions=("investigator",),
            timeout_seconds=2.0,
            retry_policy=RetryPolicy(max_retries=1, backoff_seconds=0.05),
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=512,
            supported_scopes=("workspace",),
            handler=flaky_handler,
        )
    )

    async def slow_handler(_args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
        await asyncio.sleep(1.0)
        return ProviderOutput(data={}, source="slow")

    reg.register(
        ToolDefinition(
            name="slow_tool",
            version="1.0.0",
            description="Slow tool",
            category="service",
            input_schema=_EchoInput,
            output_schema=None,
            required_permissions=("investigator",),
            timeout_seconds=0.1,
            retry_policy=RetryPolicy(max_retries=0),
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=1024,
            supported_scopes=("workspace",),
            handler=slow_handler,
        )
    )

    gw = ToolExecutionGateway(reg)
    ctx = _make_ctx()

    res = await gw.execute(
        tool_name="flaky_tool", raw_args={"msg": "ok"}, context=ctx, session=db_session
    )
    assert attempts == 2
    assert res.status == "SUCCESS"
    assert res.truncated is True
    assert "sk-1234567890" not in str(res.data)

    timeout_res = await gw.execute(
        tool_name="slow_tool", raw_args={}, context=ctx, session=db_session
    )
    assert timeout_res.status == "TIMEOUT"

    budget_res = await gw.execute(
        tool_name="flaky_tool",
        raw_args={},
        context=_make_ctx(budget=0),
        session=db_session,
    )
    assert budget_res.status == "BUDGET_EXCEEDED"


async def test_litellm_adapter_rejects_unknown_and_malformed_calls(
    db_session: AsyncSession,
) -> None:
    """LiteLLM adapter rejects malformed JSON and unregistered tools cleanly."""
    ctx = _make_ctx()
    bad_json = await execute_litellm_tool_call(
        {"function": {"name": "get_database_stats", "arguments": "{bad json"}},
        context=ctx,
        session=db_session,
    )
    assert bad_json.status == "INVALID_INPUT"

    unknown = await execute_litellm_tool_call(
        {"function": {"name": "exec_arbitrary_shell", "arguments": "{}"}},
        context=ctx,
        session=db_session,
    )
    assert unknown.status == "INVALID_INPUT"
    assert unknown.error is not None
    assert unknown.error.code == "UNKNOWN_TOOL"
