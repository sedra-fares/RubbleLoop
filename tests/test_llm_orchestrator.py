
"""Tests for automatic LLM and MCP orchestration."""

import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest
from google.genai import types

from rubbleloop.llm.mcp_client import MCPToolError
from rubbleloop.llm.orchestrator import (
    AssistantResult,
    OrchestrationError,
    RubbleLoopOrchestrator,
)
from rubbleloop.llm.provider import (
    LLMToolResponse,
    ToolCall,
    ToolResult,
)


MODEL = "gemini-3.1-flash-lite"

MCP_TOOLS = [
    {
        "name": "resolve_location",
        "description": "Resolve a geographic location.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "area_type": {
                    "enum": [
                        "governorate",
                        "locality",
                        "neighborhood",
                        None,
                    ],
                },
            },
            "required": ["name"],
        },
    },
    {
        "name": "get_debris_by_area",
        "description": "Return debris quantities by area.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "area_type": {
                    "enum": ["locality", "neighborhood"],
                },
                "area_code": {"type": "string"},
            },
            "required": ["area_type"],
        },
    },
    {
        "name": "get_debris_statistics",
        "description": "Return Gaza-wide debris statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "health_check",
        "description": "Check MCP server health.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


def model_response(text="", calls=()):
    parts = []

    if text:
        parts.append(
            types.Part.from_text(text=text)
        )

    for call in calls:
        parts.append(
            types.Part(
                function_call=types.FunctionCall(
                    name=call.name,
                    args=call.arguments,
                    id=call.call_id,
                )
            )
        )

    return (
        LLMToolResponse(
            model=MODEL,
            provider="gemini",
            text=text,
            tool_calls=tuple(calls),
        ),
        types.Content(
            role="model",
            parts=parts,
        ),
    )


def resolve_call(name="Jabalia", area_type=None):
    arguments = {"name": name}

    if area_type is not None:
        arguments["area_type"] = area_type

    return ToolCall(
        name="resolve_location",
        arguments=arguments,
    )


def debris_call():
    return ToolCall(
        name="get_debris_by_area",
        arguments={
            "area_type": "locality",
            "area_code": "24552790",
        },
    )


def statistics_call():
    return ToolCall(
        name="get_debris_statistics",
        arguments={},
    )


@pytest.fixture
def setup():
    provider = MagicMock()
    client = MagicMock()
    session = object()

    @asynccontextmanager
    async def connect():
        yield session

    client.connect.side_effect = connect

    client.list_tools = AsyncMock(
        return_value=MCP_TOOLS
    )

    client.call_tool = AsyncMock()

    assistant = RubbleLoopOrchestrator(
        provider=provider,
        mcp_client=client,
    )

    return assistant, provider, client, session


def test_direct_text_response(setup):
    assistant, provider, client, _ = setup

    provider.generate_with_tools.return_value = (
        model_response(text="Hello.")
    )

    result = asyncio.run(
        assistant.ask("Hello")
    )

    assert isinstance(result, AssistantResult)
    assert result.answer == "Hello."
    assert result.rounds == 1
    assert result.tool_calls == ()
    assert result.tool_results == ()

    client.call_tool.assert_not_called()


def test_single_tool_execution(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text="Total debris: 1000 tonnes."),
    ]

    client.call_tool.return_value = {
        "total_debris_tonnes": 1000,
    }

    result = asyncio.run(
        assistant.ask("Debris in the entire Gaza Strip?")
    )

    assert result.rounds == 2
    assert len(result.tool_calls) == 1
    assert len(result.tool_results) == 1
    assert not result.tool_results[0].is_error

    client.call_tool.assert_awaited_once_with(
        session,
        "get_debris_statistics",
        {},
    )


def test_multi_step_tool_execution(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[resolve_call()]),
        model_response(calls=[debris_call()]),
        model_response(text="Debris: 6137698.83 tonnes."),
    ]

    client.call_tool.side_effect = [
        {
            "status": "resolved",
            "matches": [
                {
                    "area_type": "locality",
                    "area_code": "24552790",
                }
            ],
        },
        {
            "results": [
                {"debris_tonnes": 6137698.83}
            ],
        },
    ]

    result = asyncio.run(
        assistant.ask("How much debris is in Jabalia?")
    )

    assert result.rounds == 3

    assert [
        call.name for call in result.tool_calls
    ] == [
        "resolve_location",
        "get_debris_by_area",
    ]

    assert client.call_tool.await_count == 2

    assert all(
        not item.is_error
        for item in result.tool_results
    )

    assert "6137698.83" in result.answer


def test_arabic_question(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[resolve_call("جباليا")]
        ),
        model_response(calls=[debris_call()]),
        model_response(text="كمية الركام 6137698 طن."),
    ]

    client.call_tool.side_effect = [
        {"status": "resolved"},
        {"debris_tonnes": 6137698},
    ]

    result = asyncio.run(
        assistant.ask("كم كمية الركام في جباليا؟")
    )

    assert result.answer == "كمية الركام 6137698 طن."

    assert result.tool_calls[0].arguments == {
        "name": "جباليا",
    }


def test_unsupported_scope_removed(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[
                resolve_call("Gaza", "locality")
            ]
        ),
        model_response(text="Please clarify the location."),
    ]

    client.call_tool.return_value = {
        "status": "ambiguous",
    }

    result = asyncio.run(
        assistant.ask("How much debris is in Gaza?")
    )

    client.call_tool.assert_awaited_once_with(
        session,
        "resolve_location",
        {"name": "Gaza"},
    )

    assert "area_type" not in (
        result.tool_calls[0].arguments
    )


def test_explicit_scope_added(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[resolve_call("Khan Yunis")]
        ),
        model_response(text="Location resolved."),
    ]

    client.call_tool.return_value = {
        "status": "resolved",
    }

    asyncio.run(
        assistant.ask("Khan Yunis locality")
    )

    client.call_tool.assert_awaited_once_with(
        session,
        "resolve_location",
        {
            "name": "Khan Yunis",
            "area_type": "locality",
        },
    )


@pytest.mark.parametrize(
    "status",
    ["ambiguous", "not_found"],
)
def test_unresolved_location_blocks_later_tools(
    setup,
    status,
):
    assistant, provider, client, _ = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[resolve_call("Gaza")]),
        model_response(calls=[debris_call()]),
        model_response(text="Location clarification needed."),
    ]

    client.call_tool.return_value = {
        "status": status,
    }

    result = asyncio.run(
        assistant.ask("How much debris is in Gaza?")
    )

    assert client.call_tool.await_count == 1
    assert len(result.tool_results) == 2
    assert result.tool_results[1].is_error

    assert "Geographic resolution is incomplete" in (
        result.tool_results[1].result["error"]
    )


def test_ambiguity_blocks_same_round_tools(setup):
    assistant, provider, client, _ = setup

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[
                resolve_call("Gaza"),
                debris_call(),
            ]
        ),
        model_response(text="Please clarify."),
    ]

    client.call_tool.return_value = {
        "status": "ambiguous",
    }

    result = asyncio.run(
        assistant.ask("How much debris is in Gaza?")
    )

    assert client.call_tool.await_count == 1
    assert result.tool_results[1].is_error


@pytest.mark.parametrize(
    "call",
    [
        ToolCall(name="unknown_tool", arguments={}),
        ToolCall(name="health_check", arguments={}),
        ToolCall(name="resolve_location", arguments={}),
        ToolCall(
            name="get_debris_statistics",
            arguments={"unexpected": True},
        ),
    ],
)
def test_invalid_calls_are_not_executed(setup, call):
    assistant, provider, client, _ = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[call]),
        model_response(text="Unable to complete analysis."),
    ]

    result = asyncio.run(
        assistant.ask("Analyze debris.")
    )

    client.call_tool.assert_not_called()

    assert len(result.tool_results) == 1
    assert result.tool_results[0].is_error


def test_mcp_error_returned_to_model(setup):
    assistant, provider, client, _ = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text="Analysis unavailable."),
    ]

    client.call_tool.side_effect = MCPToolError(
        "Spatial data unavailable."
    )

    result = asyncio.run(
        assistant.ask("Debris in the entire Gaza Strip?")
    )

    assert result.tool_results[0].is_error

    assert result.tool_results[0].result == {
        "error": "Spatial data unavailable.",
    }


def test_failed_resolution_blocks_execution(setup):
    assistant, provider, client, _ = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[resolve_call()]),
        model_response(calls=[debris_call()]),
        model_response(text="Location unavailable."),
    ]

    client.call_tool.side_effect = MCPToolError(
        "Resolution failed."
    )

    result = asyncio.run(
        assistant.ask("Debris in Jabalia?")
    )

    assert client.call_tool.await_count == 1

    assert all(
        item.is_error
        for item in result.tool_results
    )


def test_multiple_tools_in_one_round(setup):
    assistant, provider, client, _ = setup

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[
                statistics_call(),
                statistics_call(),
            ]
        ),
        model_response(text="Analysis completed."),
    ]

    client.call_tool.return_value = {
        "total_debris_tonnes": 1000,
    }

    result = asyncio.run(
        assistant.ask("Return debris statistics.")
    )

    assert result.rounds == 2
    assert len(result.tool_calls) == 2
    assert client.call_tool.await_count == 2


def test_health_check_not_exposed(setup):
    assistant, provider, _, _ = setup

    provider.generate_with_tools.return_value = (
        model_response(text="Hello.")
    )

    asyncio.run(
        assistant.ask("Hello")
    )

    arguments = (
        provider.generate_with_tools.call_args.args
    )

    tool_definitions = arguments[1]

    assert "health_check" not in {
        tool.name for tool in tool_definitions
    }


def test_tool_result_forwarded_to_model(setup):
    assistant, provider, client, _ = setup

    captured_contents = []

    responses = iter([
        model_response(calls=[statistics_call()]),
        model_response(text="Analysis completed."),
    ])

    def generate(contents, tools, **kwargs):
        captured_contents.append(list(contents))
        return next(responses)

    provider.generate_with_tools.side_effect = generate

    client.call_tool.return_value = {
        "total_debris_tonnes": 1000,
    }

    asyncio.run(
        assistant.ask("Return debris statistics.")
    )

    function_response = (
        captured_contents[1][-1]
        .parts[0]
        .function_response
    )

    assert function_response.name == (
        "get_debris_statistics"
    )

    assert function_response.response == {
        "is_error": False,
        "result": {
            "total_debris_tonnes": 1000,
        },
    }


def test_function_response_preserves_call_id():
    result = ToolResult(
        name="resolve_location",
        result={"status": "resolved"},
        call_id="call-123",
    )

    part = (
        RubbleLoopOrchestrator
        ._build_response_part(result)
    )

    assert part.function_response.id == "call-123"


def test_maximum_rounds(setup):
    assistant, provider, client, _ = setup

    assistant.max_rounds = 2

    provider.generate_with_tools.return_value = (
        model_response(calls=[statistics_call()])
    )

    client.call_tool.return_value = {
        "total_debris_tonnes": 1000,
    }

    with pytest.raises(
        OrchestrationError,
        match="Maximum reasoning rounds",
    ):
        asyncio.run(
            assistant.ask("Return debris statistics.")
        )

    assert client.call_tool.await_count == 1


def test_maximum_tool_calls(setup):
    assistant, provider, client, _ = setup

    assistant.max_tool_calls = 1

    provider.generate_with_tools.return_value = (
        model_response(
            calls=[
                statistics_call(),
                statistics_call(),
            ]
        )
    )

    with pytest.raises(
        OrchestrationError,
        match="Maximum tool calls",
    ):
        asyncio.run(
            assistant.ask("Return debris statistics.")
        )

    client.call_tool.assert_not_called()


@pytest.mark.parametrize(
    "question",
    ["", "   ", None, 123],
)
def test_invalid_question(setup, question):
    assistant, provider, client, _ = setup

    with pytest.raises(ValueError):
        asyncio.run(
            assistant.ask(question)
        )

    provider.generate_with_tools.assert_not_called()
    client.connect.assert_not_called()


@pytest.mark.parametrize(
    "value",
    [0, -1, True, 1.5, "6"],
)
def test_invalid_max_rounds(value):
    with pytest.raises(ValueError):
        RubbleLoopOrchestrator(
            provider=MagicMock(),
            max_rounds=value,
        )


@pytest.mark.parametrize(
    "value",
    [0, -1, True, 1.5, "12"],
)
def test_invalid_max_tool_calls(value):
    with pytest.raises(ValueError):
        RubbleLoopOrchestrator(
            provider=MagicMock(),
            max_tool_calls=value,
        )


def test_question_whitespace_removed(setup):
    assistant, provider, _, _ = setup

    provider.generate_with_tools.return_value = (
        model_response(text="Hello.")
    )

    result = asyncio.run(
        assistant.ask("  Hello  ")
    )

    assert result.question == "Hello"


def test_provider_error_propagates(setup):
    assistant, provider, _, _ = setup

    provider.generate_with_tools.side_effect = (
        RuntimeError("Gemini unavailable.")
    )

    with pytest.raises(
        RuntimeError,
        match="Gemini unavailable",
    ):
        asyncio.run(
            assistant.ask("Analyze debris.")
        )
