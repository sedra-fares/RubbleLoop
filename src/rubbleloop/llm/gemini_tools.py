
"""Convert provider-independent tools into Gemini declarations."""

from copy import deepcopy

from google.genai import types

from rubbleloop.llm.provider import ToolDefinition


def build_function_declarations(
    tools: list[ToolDefinition],
) -> list[types.FunctionDeclaration]:
    """Convert tool definitions into Gemini function declarations."""

    return [
        types.FunctionDeclaration(
            name=tool.name,
            description=tool.description,
            parameters_json_schema=deepcopy(
                tool.input_schema
            ),
        )
        for tool in tools
    ]


def build_gemini_tools(
    tools: list[ToolDefinition],
) -> list[types.Tool]:
    """Build Gemini tool configuration."""

    if not tools:
        return []

    return [
        types.Tool(
            function_declarations=build_function_declarations(
                tools
            )
        )
    ]
