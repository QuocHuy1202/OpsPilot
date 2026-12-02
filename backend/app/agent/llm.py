"""LiteLLM provider abstraction for OpsPilot."""

from dataclasses import dataclass
from typing import Any

import litellm

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, ConfigurationError


class LLMTimeoutError(AppError):
    """Raised when an LLM request exceeds the configured timeout."""

    def __init__(self, message: str = "LLM request timed out") -> None:
        super().__init__(code="LLM_TIMEOUT", message=message, status_code=504)


class LLMBudgetExceededError(AppError):
    """Raised when token or cost budget is exhausted."""

    def __init__(self, message: str = "LLM token or cost budget exceeded") -> None:
        super().__init__(code="BUDGET_EXCEEDED", message=message, status_code=429)


class LLMProviderError(AppError):
    """Raised when the upstream LLM provider fails."""

    def __init__(self, message: str = "Upstream LLM provider error") -> None:
        super().__init__(code="LLM_UNAVAILABLE", message=message, status_code=502)


@dataclass(frozen=True)
class LLMUsage:
    """Token and cost metadata returned by an LLM completion."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float


@dataclass(frozen=True)
class LLMCompletionResult:
    """Structured result from an LLMGateway completion call."""

    model: str
    content: str | None
    tool_calls: list[dict[str, Any]]
    usage: LLMUsage


class LLMGateway:
    """Provider-agnostic LLM gateway backed by LiteLLM."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def resolve_model(self, *, evaluation: bool = False) -> str:
        """Resolve provider-prefixed model string from environment settings."""
        model = (
            self._settings.eval_llm_model
            if evaluation and self._settings.eval_llm_model
            else self._settings.llm_model
        )
        if not model:
            raise ConfigurationError(
                "LLM_MODEL is not configured; set LLM_MODEL in environment variables"
            )
        provider = self._settings.llm_provider.strip().lower()
        if "/" in model or provider == "openai":
            return model
        return f"{provider}/{model}"

    def ensure_configured(self, *, evaluation: bool = False) -> str:
        """Validate that model and required credentials are present before calling LLM."""
        resolved = self.resolve_model(evaluation=evaluation)
        provider = self._settings.llm_provider.strip().lower()
        requires_key = provider not in ("ollama", "ollama_chat")
        if requires_key and not self._settings.llm_api_key:
            raise ConfigurationError(
                f"LLM_API_KEY is missing for provider '{provider}'. "
                "Set LLM_API_KEY to enable LLM-dependent operations."
            )
        return resolved

    async def complete(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_format: type[Any] | dict[str, Any] | None = None,
        evaluation: bool = False,
        tokens_already_used: int = 0,
    ) -> LLMCompletionResult:
        """Execute an async LiteLLM completion with bounded retries, timeout, and budget."""
        if tokens_already_used >= self._settings.max_run_tokens:
            raise LLMBudgetExceededError("Token budget exhausted before LLM call")

        model = self.ensure_configured(evaluation=evaluation)

        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "timeout": self._settings.llm_timeout_seconds,
            "num_retries": self._settings.llm_max_retries,
        }
        if self._settings.llm_api_key:
            kwargs["api_key"] = self._settings.llm_api_key
        if self._settings.llm_api_base:
            kwargs["api_base"] = self._settings.llm_api_base
        if tools is not None:
            kwargs["tools"] = tools
        if response_format is not None:
            kwargs["response_format"] = response_format

        try:
            response = await litellm.acompletion(**kwargs)
        except TimeoutError as exc:
            raise LLMTimeoutError("LLM provider request timed out") from exc
        except Exception as exc:
            if "timeout" in str(exc).lower():
                raise LLMTimeoutError("LLM provider request timed out") from exc
            raise LLMProviderError(f"LLM completion failed: {type(exc).__name__}") from exc

        choice = response.choices[0]
        message = choice.message
        raw_tool_calls = getattr(message, "tool_calls", None) or []
        tool_calls = [
            tc.model_dump() if hasattr(tc, "model_dump") else dict(tc) for tc in raw_tool_calls
        ]

        usage_obj = getattr(response, "usage", None)
        prompt_tokens = int(getattr(usage_obj, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage_obj, "completion_tokens", 0) or 0)
        total_tokens = int(
            getattr(usage_obj, "total_tokens", prompt_tokens + completion_tokens) or 0
        )

        try:
            cost_usd = float(litellm.completion_cost(completion_response=response) or 0.0)
        except Exception:
            cost_usd = 0.0

        return LLMCompletionResult(
            model=model,
            content=getattr(message, "content", None),
            tool_calls=tool_calls,
            usage=LLMUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                estimated_cost_usd=cost_usd,
            ),
        )
