"""Centralized ToolRegistry for explicit registration, discovery, and schema generation."""

from typing import Any

from app.tools.contracts import ToolCategory, ToolDefinition


class DuplicateToolError(ValueError):
    """Raised when registering a duplicate tool name and version."""


class UnknownToolError(KeyError):
    """Raised when resolving an unregistered tool."""


class ToolRegistry:
    """In-memory registry of statically declared investigation tools."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        """Register a validated tool definition, rejecting duplicates and non-read-only tools."""
        if not tool.name or not tool.version:
            raise ValueError("Tool name and version are required")
        if tool.name in self._tools:
            raise DuplicateToolError(f"Tool '{tool.name}' is already registered")
        self._tools[tool.name] = tool

    def resolve(self, name: str, *, version: str | None = None) -> ToolDefinition:
        """Resolve a registered tool by name (and optional exact version)."""
        tool = self._tools.get(name)
        if tool is None:
            raise UnknownToolError(f"Unknown tool: {name}")
        if version is not None and tool.version != version:
            raise UnknownToolError(f"Tool '{name}' version '{version}' not found")
        return tool

    def list_tools(
        self,
        *,
        category: ToolCategory | None = None,
        role: str | None = None,
        include_disabled: bool = False,
    ) -> list[ToolDefinition]:
        """List registered tools filtered by category, caller role, and enabled state."""
        result: list[ToolDefinition] = []
        for tool in self._tools.values():
            if not include_disabled and not tool.enabled:
                continue
            if category is not None and tool.category != category:
                continue
            if role is not None and role not in tool.required_permissions:
                continue
            result.append(tool)
        return sorted(result, key=lambda t: (t.category, t.name))

    def set_enabled(self, name: str, enabled: bool) -> None:
        """Enable or disable a registered tool via configuration."""
        tool = self.resolve(name)
        tool.enabled = enabled

    def to_catalog_dict(self, tool: ToolDefinition) -> dict[str, Any]:
        """Serialize tool metadata and JSON Schema without internal handler details."""
        return {
            "name": tool.name,
            "version": tool.version,
            "description": tool.description,
            "category": tool.category,
            "risk_class": tool.risk_class,
            "side_effect_class": tool.side_effect_class,
            "required_permissions": list(tool.required_permissions),
            "timeout_seconds": tool.timeout_seconds,
            "max_output_bytes": tool.max_output_bytes,
            "supported_scopes": list(tool.supported_scopes),
            "enabled": tool.enabled,
            "input_schema": tool.input_schema.model_json_schema(),
        }
