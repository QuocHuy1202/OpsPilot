"""Abstract base class for OpsPilot Phase 11 task-level AgentRuntimes."""

from abc import ABC, abstractmethod

from app.agent.runtime.contracts import (
    AgentTaskRequest,
    AgentTaskResult,
    RuntimeCapabilities,
    RuntimeExecutionMode,
    RuntimeHealth,
)


class AgentRuntime(ABC):
    """Task-level AgentRuntime interface (distinct from raw LLM chat proxy)."""

    mode: RuntimeExecutionMode
    display_name: str

    @abstractmethod
    def get_capabilities(self) -> RuntimeCapabilities:
        """Return static capabilities of this runtime."""

    @abstractmethod
    async def check_health(
        self,
        *,
        active_tasks: int = 0,
        pending_tasks: int = 0,
    ) -> RuntimeHealth:
        """Probe installation, authentication, and readiness without fabricating status."""

    @abstractmethod
    async def execute_task(self, request: AgentTaskRequest) -> AgentTaskResult:
        """Execute or enqueue a bounded agent task."""
