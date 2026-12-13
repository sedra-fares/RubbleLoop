
"""Validate LLM-generated tool calls against MCP schemas."""

import json
from copy import deepcopy
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from rubbleloop.llm.provider import (
    ToolCall,
    ToolDefinition,
)


class ToolValidationError(ValueError):
    """Raised when an LLM-generated tool call is invalid."""


def validate_tool_call(
    tool_call: ToolCall,
    registry: dict[str, ToolDefinition],
) -> dict[str, Any]:
    """Validate a tool call before MCP execution."""

    if (
        not isinstance(tool_call.name, str)
        or not tool_call.name.strip()
    ):
        raise ToolValidationError(
            "Tool name must not be empty."
        )

    if tool_call.name == "health_check":
        raise ToolValidationError(
            "Internal tools cannot be called by the LLM."
        )

    if tool_call.name not in registry:
        raise ToolValidationError(
            f"Unknown tool: '{tool_call.name}'."
        )

    if not isinstance(tool_call.arguments, dict):
        raise ToolValidationError(
            "Tool arguments must be a dictionary."
        )

    arguments = deepcopy(tool_call.arguments)

    try:
        json.dumps(arguments, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ToolValidationError(
            "Tool arguments must be JSON-compatible."
        ) from exc

    schema = deepcopy(
        registry[tool_call.name].input_schema
    )

    # Reject unexpected arguments even if the original
    # MCP schema does not explicitly prohibit them.
    schema["additionalProperties"] = False

    validator = Draft202012Validator(schema)

    try:
        validator.validate(arguments)
    except ValidationError as exc:
        argument_path = ".".join(
            str(part) for part in exc.absolute_path
        )

        if not argument_path:
            argument_path = "arguments"

        raise ToolValidationError(
            f"Invalid arguments for '{tool_call.name}' "
            f"at '{argument_path}': {exc.message}"
        ) from exc

    return arguments
