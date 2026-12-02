"""Service Health & Dependency Specialist Agent."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.budget import BudgetManager
from app.agent.contracts import SpecialistOutput
from app.agent.llm import LLMGateway
from app.agent.workers.base import run_specialist_worker
from app.tools.contracts import ExecutionContext


async def run_service_agent(
    *,
    task: dict[str, Any],
    specialist_context: dict[str, Any],
    base_exec_context: ExecutionContext,
    budget: BudgetManager,
    session: AsyncSession,
    mode: str = "deterministic_test",
    gateway: LLMGateway | None = None,
) -> tuple[SpecialistOutput, list[dict[str, Any]]]:
    """Execute Service Agent within its health and probe tool allowlist."""
    return await run_specialist_worker(
        agent_id="service_agent",
        task=task,
        specialist_context=specialist_context,
        base_exec_context=base_exec_context,
        budget=budget,
        session=session,
        mode=mode,
        gateway=gateway,
    )
