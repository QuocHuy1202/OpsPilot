"""Agent-level tool authorization and policy enforcement."""

from app.agent.contracts import AgentDefinition
from app.tools.contracts import ToolDefinition


def filter_tools_for_agent(
    *,
    agent: AgentDefinition,
    caller_role: str,
    available_tools: list[ToolDefinition],
) -> list[ToolDefinition]:
    """Return intersection of caller permissions, read-only policy, and agent allowlist."""
    allowed_set = set(agent.allowed_tools)
    return [
        t
        for t in available_tools
        if t.enabled
        and t.risk_class == "read_only"
        and t.name in allowed_set
        and caller_role in t.required_permissions
    ]


def is_tool_allowed_for_agent(
    *,
    agent: AgentDefinition,
    tool_name: str,
    caller_role: str,
    tool: ToolDefinition | None,
) -> bool:
    """Verify tool is read-only, enabled, in agent allowlist, and permitted for caller role."""
    if tool is None or not tool.enabled:
        return False
    if tool.risk_class != "read_only":
        return False
    if tool_name not in agent.allowed_tools:
        return False
    return caller_role in tool.required_permissions
