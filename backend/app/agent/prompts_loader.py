"""Versioned system prompt loader for Phase 4 agents."""

from functools import lru_cache
from pathlib import Path

from app.agent.contracts import AgentId

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"

_PROMPT_FILES: dict[AgentId, str] = {
    "supervisor": "supervisor.md",
    "metrics_agent": "metrics.md",
    "log_agent": "logs.md",
    "database_agent": "database.md",
    "code_agent": "code.md",
    "service_agent": "service.md",
    "critic_agent": "critic.md",
    "root_cause_agent": "root_cause.md",
    "remediation_agent": "remediation.md",
    "verification_agent": "verification.md",
}


@lru_cache(maxsize=16)
def load_agent_prompt(agent_id: AgentId) -> str:
    """Load the versioned Markdown system prompt for a registered agent."""
    filename = _PROMPT_FILES[agent_id]
    path = _PROMPTS_DIR / filename
    return path.read_text(encoding="utf-8").strip()
