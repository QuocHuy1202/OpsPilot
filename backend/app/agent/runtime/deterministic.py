"""Deterministic Test and LiteLLM runtime adapters."""

from app.agent.runtime.base import AgentRuntime
from app.agent.runtime.contracts import (
    AgentTaskRequest,
    AgentTaskResult,
    RuntimeCapabilities,
    RuntimeErrorDetail,
    RuntimeHealth,
    RuntimeUsage,
)
from app.core.config import get_settings


class DeterministicTestRuntime(AgentRuntime):
    """In-process deterministic test-provider runtime for CI and contract validation."""

    mode = "deterministic_test"
    display_name = "Deterministic Test"

    def get_capabilities(self) -> RuntimeCapabilities:
        return RuntimeCapabilities(
            mode="deterministic_test",
            supports_interactive_mcp=False,
            supports_unattended_delegation=True,
            supports_streaming=True,
            max_concurrent_tasks=3,
            requires_api_key=False,
        )

    async def check_health(self, *, active_tasks: int = 0, pending_tasks: int = 0) -> RuntimeHealth:
        return RuntimeHealth(
            mode="deterministic_test",
            display_name=self.display_name,
            status="READY",
            installed=True,
            authenticated=True,
            version="deterministic-test-v1",
            selected_model="deterministic-test-v1",
            active_tasks=active_tasks,
            pending_tasks=pending_tasks,
        )

    async def execute_task(self, request: AgentTaskRequest) -> AgentTaskResult:
        return AgentTaskResult(
            task_id=request.task_id,
            task_version=request.task_version,
            agent_role=request.agent_role,
            status="COMPLETED",
            summary=f"Deterministic task execution for {request.agent_role}",
            evidence_refs=list(request.relevant_evidence_refs),
            usage=RuntimeUsage(
                input_tokens=0,
                output_tokens=0,
                total_tokens=0,
                estimated_cost_usd=0.0,
                usage_source="deterministic_test",
            ),
        )


class LiteLLMRuntime(AgentRuntime):
    """Existing API-key-backed LiteLLM runtime."""

    mode = "litellm"
    display_name = "LiteLLM (API Key)"

    def get_capabilities(self) -> RuntimeCapabilities:
        return RuntimeCapabilities(
            mode="litellm",
            supports_unattended_delegation=True,
            supports_streaming=True,
            max_concurrent_tasks=3,
            requires_api_key=True,
        )

    async def check_health(self, *, active_tasks: int = 0, pending_tasks: int = 0) -> RuntimeHealth:
        cfg = get_settings()
        has_key = bool(cfg.llm_api_key.strip())
        return RuntimeHealth(
            mode="litellm",
            display_name=self.display_name,
            status="READY" if has_key else "NOT_AUTHENTICATED",
            installed=True,
            authenticated=has_key,
            selected_model=cfg.llm_model or "(unconfigured)",
            active_tasks=active_tasks,
            pending_tasks=pending_tasks,
            error_message=None if has_key else "LLM_API_KEY is not configured.",
            setup_instructions="Set LLM_API_KEY and LLM_MODEL in .env to enable LiteLLM.",
        )

    async def execute_task(self, request: AgentTaskRequest) -> AgentTaskResult:
        cfg = get_settings()
        if not cfg.llm_api_key.strip():
            return AgentTaskResult(
                task_id=request.task_id,
                task_version=request.task_version,
                agent_role=request.agent_role,
                status="FAILED",
                error=RuntimeErrorDetail(
                    code="NOT_AUTHENTICATED",
                    message="LLM_API_KEY is not configured; cannot execute LiteLLM task.",
                ),
            )
        return AgentTaskResult(
            task_id=request.task_id,
            task_version=request.task_version,
            agent_role=request.agent_role,
            status="WAITING_FOR_RUNTIME",
            summary="Dispatched to LangGraph LiteLLM worker.",
        )
