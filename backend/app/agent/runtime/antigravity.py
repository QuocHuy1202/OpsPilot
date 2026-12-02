"""Google Antigravity Interactive MCP & Delegated runtimes + Optional Codex App Server."""

import os
import shutil
from pathlib import Path

from app.agent.runtime.base import AgentRuntime
from app.agent.runtime.contracts import (
    AgentTaskRequest,
    AgentTaskResult,
    RuntimeCapabilities,
    RuntimeErrorDetail,
    RuntimeHealth,
)
from app.core.config import get_settings


def _detect_antigravity_ide() -> tuple[bool, str]:
    """Detect Antigravity IDE installation on Windows/host without extracting credentials."""
    local_app = os.getenv("LOCALAPPDATA", "")
    if local_app:
        prod = (
            Path(local_app) / "Programs" / "Antigravity IDE" / "resources" / "app" / "product.json"
        )
        if prod.exists():
            return True, "Antigravity IDE (installed)"
    user_dir = Path.home() / ".gemini" / "antigravity"
    if user_dir.exists():
        return True, "Antigravity Workspace Detected"
    return False, ""


class AntigravityInteractiveRuntime(AgentRuntime):
    """Official Antigravity Interactive MCP runtime (Google AI Pro compatible)."""

    mode = "antigravity_interactive"
    display_name = "Antigravity Interactive (MCP)"

    def get_capabilities(self) -> RuntimeCapabilities:
        return RuntimeCapabilities(
            mode="antigravity_interactive",
            supports_interactive_mcp=True,
            supports_unattended_delegation=False,
            supports_streaming=True,
            max_concurrent_tasks=1,
            requires_api_key=False,
            requires_local_connector=False,
        )

    async def check_health(self, *, active_tasks: int = 0, pending_tasks: int = 0) -> RuntimeHealth:
        cfg = get_settings()
        enabled = cfg.external_agent_runtime_enabled
        ide_found, ver = _detect_antigravity_ide()
        # Inside Docker container, host IDE files are not mounted; MCP HTTP endpoint is still READY
        # when external_agent_runtime_enabled=true so the user's Antigravity IDE can connect via MCP.
        status = "INTERACTIVE_READY" if enabled else "UNSUPPORTED"
        return RuntimeHealth(
            mode="antigravity_interactive",
            display_name=self.display_name,
            status=status,
            installed=ide_found or enabled,
            authenticated=enabled,
            autonomous_supported=False,
            version=ver or "MCP Streamable HTTP (2025-03-26)",
            selected_model="Google AI Pro (via Antigravity IDE)",
            active_tasks=active_tasks,
            pending_tasks=pending_tasks,
            setup_instructions=(
                "Connect Antigravity IDE to OpsPilot MCP endpoint "
                "POST /api/v1/workspaces/{workspace_id}/mcp and use the "
                "'opspilot-investigator' skill to claim & submit pending tasks."
            ),
        )

    async def execute_task(self, request: AgentTaskRequest) -> AgentTaskResult:
        return AgentTaskResult(
            task_id=request.task_id,
            task_version=request.task_version,
            agent_role=request.agent_role,
            status="WAITING_FOR_USER",
            summary=(
                "Task queued for Antigravity Interactive MCP. Instruct Antigravity: "
                f"'Claim task {request.task_id} for investigation {request.investigation_id} "
                "and submit structured result via OpsPilot MCP.'"
            ),
        )


class AntigravityDelegatedRuntime(AgentRuntime):
    """Delegated Antigravity CLI/Connector runtime (enabled only when CLI + connector verified)."""

    mode = "antigravity_delegated"
    display_name = "Antigravity Delegated (CLI / Connector)"

    def get_capabilities(self) -> RuntimeCapabilities:
        return RuntimeCapabilities(
            mode="antigravity_delegated",
            supports_interactive_mcp=True,
            supports_unattended_delegation=True,
            supports_streaming=False,
            max_concurrent_tasks=1,
            requires_api_key=False,
            requires_local_connector=True,
        )

    async def check_health(self, *, active_tasks: int = 0, pending_tasks: int = 0) -> RuntimeHealth:
        agy_path = shutil.which("agy")
        if not agy_path:
            return RuntimeHealth(
                mode="antigravity_delegated",
                display_name=self.display_name,
                status="NOT_INSTALLED",
                installed=False,
                authenticated=False,
                active_tasks=active_tasks,
                pending_tasks=pending_tasks,
                error_message="Standalone 'agy' CLI not found on PATH; use antigravity_interactive.",
                setup_instructions=(
                    "Install the official 'agy' CLI and run scripts/start-local-agent-connector.ps1 "
                    "on Windows, or select 'Antigravity Interactive (MCP)'."
                ),
            )
        return RuntimeHealth(
            mode="antigravity_delegated",
            display_name=self.display_name,
            status="READY",
            installed=True,
            authenticated=True,
            version="agy-cli",
            active_tasks=active_tasks,
            pending_tasks=pending_tasks,
        )

    async def execute_task(self, request: AgentTaskRequest) -> AgentTaskResult:
        health = await self.check_health()
        if health.status != "READY":
            return AgentTaskResult(
                task_id=request.task_id,
                task_version=request.task_version,
                agent_role=request.agent_role,
                status="FAILED",
                error=RuntimeErrorDetail(
                    code=health.status,
                    message=health.error_message or "Antigravity Delegated runtime is not ready.",
                ),
            )
        return AgentTaskResult(
            task_id=request.task_id,
            task_version=request.task_version,
            agent_role=request.agent_role,
            status="WAITING_FOR_RUNTIME",
            summary="Queued for Windows Local Agent Connector.",
        )


class CodexAppServerRuntime(AgentRuntime):
    """Optional OpenAI Codex App Server runtime (Sign in with ChatGPT)."""

    mode = "codex_app_server"
    display_name = "Codex App Server (Optional)"

    def get_capabilities(self) -> RuntimeCapabilities:
        return RuntimeCapabilities(
            mode="codex_app_server",
            supports_interactive_mcp=True,
            supports_unattended_delegation=True,
            supports_streaming=True,
            max_concurrent_tasks=1,
            requires_api_key=False,
            requires_local_connector=True,
        )

    async def check_health(self, *, active_tasks: int = 0, pending_tasks: int = 0) -> RuntimeHealth:
        cfg = get_settings()
        if not cfg.codex_runtime_enabled:
            return RuntimeHealth(
                mode="codex_app_server",
                display_name=self.display_name,
                status="UNSUPPORTED",
                installed=bool(shutil.which("codex")),
                authenticated=False,
                error_message="CODEX_RUNTIME_ENABLED=false.",
                setup_instructions="Install Codex CLI, run 'codex login' (Sign in with ChatGPT), and set CODEX_RUNTIME_ENABLED=true.",
            )
        codex_path = shutil.which("codex")
        if not codex_path:
            return RuntimeHealth(
                mode="codex_app_server",
                display_name=self.display_name,
                status="NOT_INSTALLED",
                installed=False,
                authenticated=False,
                error_message="Codex CLI ('codex') not found on PATH.",
                setup_instructions="Install OpenAI Codex CLI and authenticate via Sign in with ChatGPT.",
            )
        return RuntimeHealth(
            mode="codex_app_server",
            display_name=self.display_name,
            status="NOT_AUTHENTICATED",
            installed=True,
            authenticated=False,
            error_message="Codex Sign in with ChatGPT session not verified.",
        )

    async def execute_task(self, request: AgentTaskRequest) -> AgentTaskResult:
        health = await self.check_health()
        if health.status != "READY":
            return AgentTaskResult(
                task_id=request.task_id,
                task_version=request.task_version,
                agent_role=request.agent_role,
                status="FAILED",
                error=RuntimeErrorDetail(
                    code=health.status,
                    message=health.error_message or "Codex App Server is not ready.",
                ),
            )
        return AgentTaskResult(
            task_id=request.task_id,
            task_version=request.task_version,
            agent_role=request.agent_role,
            status="WAITING_FOR_RUNTIME",
            summary="Queued for Codex App Server.",
        )
