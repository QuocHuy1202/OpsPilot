"""Unit tests for LiteLLM gateway abstraction."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.agent.llm import (
    LLMBudgetExceededError,
    LLMGateway,
    LLMTimeoutError,
)
from app.core.config import Settings
from app.core.exceptions import ConfigurationError


def test_missing_credentials_raises_configuration_error() -> None:
    """Missing LLM_API_KEY raises ConfigurationError while app still starts."""
    settings = Settings(_env_file=None, llm_model="gpt-4o-mini", llm_api_key="")
    gateway = LLMGateway(settings=settings)
    with pytest.raises(ConfigurationError):
        gateway.ensure_configured()


async def test_budget_exceeded_blocks_call() -> None:
    """Calls exceeding MAX_RUN_TOKENS are blocked before hitting provider."""
    settings = Settings(
        _env_file=None,
        llm_model="gpt-4o-mini",
        llm_api_key="sk-test-placeholder",
        max_run_tokens=100,
    )
    gateway = LLMGateway(settings=settings)
    with pytest.raises(LLMBudgetExceededError):
        await gateway.complete(
            messages=[{"role": "user", "content": "hello"}],
            tokens_already_used=100,
        )


async def test_mocked_completion_returns_usage_and_tool_calls() -> None:
    """Mocked LiteLLM response maps content, tool_calls, and token usage."""
    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        llm_model="gpt-4o-mini",
        llm_api_key="sk-test-placeholder",
    )
    gateway = LLMGateway(settings=settings)

    fake_response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content="Checking service health",
                    tool_calls=[
                        {"id": "call_1", "type": "function", "function": {"name": "get_health"}}
                    ],
                )
            )
        ],
        usage=SimpleNamespace(prompt_tokens=12, completion_tokens=8, total_tokens=20),
    )

    with (
        patch("app.agent.llm.litellm.acompletion", new=AsyncMock(return_value=fake_response)),
        patch("app.agent.llm.litellm.completion_cost", return_value=0.0001),
    ):
        result = await gateway.complete(messages=[{"role": "user", "content": "investigate"}])

    assert result.model == "gpt-4o-mini"
    assert result.content == "Checking service health"
    assert len(result.tool_calls) == 1
    assert result.usage.total_tokens == 20
    assert result.usage.estimated_cost_usd == 0.0001


async def test_timeout_mapped_to_typed_error() -> None:
    """Provider TimeoutError is mapped to LLMTimeoutError."""
    settings = Settings(
        _env_file=None,
        llm_model="gpt-4o-mini",
        llm_api_key="sk-test-placeholder",
    )
    gateway = LLMGateway(settings=settings)

    with (
        patch("app.agent.llm.litellm.acompletion", new=AsyncMock(side_effect=TimeoutError())),
        pytest.raises(LLMTimeoutError),
    ):
        await gateway.complete(messages=[{"role": "user", "content": "investigate"}])
