"""Centralized AgentRuntime registry & fail-closed capability gateway."""

from functools import lru_cache

from app.agent.runtime.antigravity import (
    AntigravityDelegatedRuntime,
    AntigravityInteractiveRuntime,
    CodexAppServerRuntime,
)
from app.agent.runtime.base import AgentRuntime
from app.agent.runtime.contracts import RuntimeExecutionMode, RuntimeHealth
from app.agent.runtime.deterministic import DeterministicTestRuntime, LiteLLMRuntime


class AgentRuntimeRegistry:
    """Registry of all supported OpsPilot Phase 11 AgentRuntimes."""

    def __init__(self) -> None:
        self._runtimes: dict[RuntimeExecutionMode, AgentRuntime] = {
            "deterministic_test": DeterministicTestRuntime(),
            "litellm": LiteLLMRuntime(),
            "antigravity_interactive": AntigravityInteractiveRuntime(),
            "antigravity_delegated": AntigravityDelegatedRuntime(),
            "codex_app_server": CodexAppServerRuntime(),
        }

    def get(self, mode: RuntimeExecutionMode | str) -> AgentRuntime:
        """Resolve runtime by mode without silent fallback."""
        if mode not in self._runtimes:
            raise ValueError(f"Unsupported runtime execution mode: {mode}")
        return self._runtimes[mode]

    async def list_health(
        self,
        *,
        active_tasks: int = 0,
        pending_tasks: int = 0,
    ) -> list[RuntimeHealth]:
        """Return probed health for every registered runtime."""
        out: list[RuntimeHealth] = []
        for runtime in self._runtimes.values():
            out.append(
                await runtime.check_health(
                    active_tasks=active_tasks,
                    pending_tasks=pending_tasks,
                )
            )
        return out


@lru_cache(maxsize=1)
def get_runtime_registry() -> AgentRuntimeRegistry:
    """Return cached AgentRuntimeRegistry."""
    return AgentRuntimeRegistry()
