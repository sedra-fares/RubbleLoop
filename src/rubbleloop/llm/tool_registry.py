
"""Convert MCP tool metadata into LLM tool definitions."""

from copy import deepcopy
from typing import Any

from rubbleloop.llm.provider import ToolDefinition


def build_tool_registry(
    mcp_tools: list[dict[str, Any]],
) -> dict[str, ToolDefinition]:
    """Build a registry from dynamically discovered MCP tools."""

    registry: dict[str, ToolDefinition] = {}

    for tool in mcp_tools:
        name = tool.get("name")
        description = tool.get("description")
        input_schema = tool.get("inputSchema")

        if not isinstance(name, str) or not name.strip():
            raise ValueError("MCP tool name must not be empty.")

        if not isinstance(description, str) or not description.strip():
            raise ValueError(
                f"Tool '{name}' has no valid description."
            )

        if not isinstance(input_schema, dict):
            raise ValueError(
                f"Tool '{name}' has no valid input schema."
            )

        if input_schema.get("type") != "object":
            raise ValueError(
                f"Tool '{name}' must have an object input schema."
            )

        if name in registry:
            raise ValueError(
                f"Duplicate MCP tool name: '{name}'."
            )

        registry[name] = ToolDefinition(
            name=name,
            description=description,
            input_schema=deepcopy(input_schema),
        )

    return registry


def get_tool_definitions(
    registry: dict[str, ToolDefinition],
) -> list[ToolDefinition]:
    """Return tools available for LLM selection."""

    return [
        tool
        for name, tool in registry.items()
        if name != "health_check"
    ]
