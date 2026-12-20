
"""Tests for automatic LLM and MCP orchestration."""

import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock
from rubbleloop.llm.conversation import (
    ConversationContext,
    ConversationTurn,
)
import pytest
from google.genai import types
import json

from rubbleloop.llm.conversation import (
    ConversationContext,
    ConversationTurn,
)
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
        {
            "status": "resolved",
            "matches": [
                {
                    "area_type": "locality",
                    "area_code": "24552790",
                }
            ],
        },
        {"debris_tonnes": 6137698},
    ]

    result = asyncio.run(
        assistant.ask("كم كمية الركام في جباليا؟")
    )

    assert result.answer == "كمية الركام 6137698 طن."
    assert result.validation.has_evidence is True
    assert client.call_tool.await_count == 2
    assert not any(
        item.is_error for item in result.tool_results
    )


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
    "status, expected_clarification",
    [
        ("ambiguous", True),
        ("not_found", False),
    ],
)
def test_unresolved_location_blocks_later_tools(
    setup,
    status,
    expected_clarification,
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
    assert result.validation.requires_clarification is expected_clarification
    if status == "not_found":
        assert "location was not found" in result.answer
        assert not result.validation.has_evidence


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


def test_conversation_context_integration(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext()

    provider.generate_with_tools.side_effect = [
        model_response(text="Hello!"),
        model_response(text="I can analyze debris."),
    ]

    asyncio.run(
        assistant.ask("Hello", context=context)
    )

    asyncio.run(
        assistant.ask(
            "What can you do?",
            context=context,
        )
    )

    assert context.turn_count == 2
    assert context.turns[0].question == "Hello"
    assert context.latest_turn.answer == (
        "I can analyze debris."
    )

    client.call_tool.assert_not_called()


def test_unverified_identifier_blocked(setup):
    assistant, provider, client, _ = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[debris_call()]),
        model_response(text="Location verification needed."),
    ]

    result = asyncio.run(
        assistant.ask("How much debris is in Jabalia?")
    )

    client.call_tool.assert_not_called()

    assert result.tool_results[0].is_error

    assert "has not been verified" in (
        result.tool_results[0].result["error"]
    )


def test_verified_identifier_reused(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext()

    provider.generate_with_tools.side_effect = [
        model_response(calls=[resolve_call()]),
        model_response(text="Jabalia identified."),
        model_response(calls=[debris_call()]),
        model_response(text="Estimated debris: 100 tonnes."),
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
        {"debris_tonnes": 100},
    ]

    asyncio.run(
        assistant.ask(
            "Identify Jabalia.",
            context=context,
        )
    )

    result = asyncio.run(
        assistant.ask(
            "How much debris is there?",
            context=context,
        )
    )

    assert client.call_tool.await_count == 2
    assert len(result.tool_calls) == 1
    assert not result.tool_results[0].is_error
    assert result.validation.has_evidence


def test_reduced_payload_and_full_trace(setup):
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
        "geometry": {"coordinates": [1, 2]},
        "results": list(range(50)),
        "summary": {"total": 1000},
    }

    result = asyncio.run(
        assistant.ask("Return debris statistics.")
    )

    reduced = (
        captured_contents[1][-1]
        .parts[0]
        .function_response
        .response["result"]
    )

    original = result.tool_results[0].result

    assert "geometry" not in reduced
    assert len(reduced["results"]) == 20
    assert reduced["llm_records_truncated"] is True
    assert reduced["summary"]["total"] == 1000

    assert "geometry" in original
    assert len(original["results"]) == 50


def test_historical_evidence_sent_to_model(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext()

    captured_contents = []

    responses = iter([
        model_response(calls=[statistics_call()]),
        model_response(text="Approximately 100 tonnes."),
        model_response(text="The exact value was 100.12345."),
    ])

    def generate(contents, tools, **kwargs):
        captured_contents.append(list(contents))
        return next(responses)

    provider.generate_with_tools.side_effect = generate

    client.call_tool.return_value = {
        "total_debris_tonnes": 100.12345,
    }

    asyncio.run(
        assistant.ask(
            "Return debris statistics.",
            context=context,
        )
    )

    result = asyncio.run(
        assistant.ask(
            "What was the exact value?",
            context=context,
        )
    )

    current_message = captured_contents[2][-1]

    evidence_text = next(
        part.text
        for part in current_message.parts
        if part.text
        and part.text.startswith("Historical MCP evidence")
    )

    evidence = json.loads(
        evidence_text.split("\n", 1)[1]
    )

    assert (
        evidence[0]["tool_results"][0]
        ["result"]["total_debris_tonnes"]
        == 100.12345
    )

    assert result.tool_calls == ()
    assert result.validation.has_evidence
    assert client.call_tool.await_count == 1


def test_validation_metadata_attached(setup):
    assistant, provider, client, _ = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text="Estimated debris: 100 tonnes."),
    ]

    client.call_tool.return_value = {
        "total_debris_tonnes": 100,
    }

    result = asyncio.run(
        assistant.ask("Return debris statistics.")
    )

    assert result.validation is not None
    assert result.validation.is_valid
    assert result.validation.has_evidence
    assert not result.validation.requires_clarification
    assert result.validation.warnings == ()


def test_empty_final_response_rejected(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext()

    provider.generate_with_tools.return_value = (
        model_response(text="   ")
    )

    with pytest.raises(
        OrchestrationError,
        match="Assistant response validation failed",
    ):
        asyncio.run(
            assistant.ask("Hello", context=context)
        )

    assert context.turn_count == 0
    client.call_tool.assert_not_called()


def test_ambiguity_validation_metadata(setup):
    assistant, provider, client, _ = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[resolve_call("Gaza")]),
        model_response(text="Which Gaza location?"),
    ]

    client.call_tool.return_value = {
        "status": "ambiguous",
    }

    result = asyncio.run(
        assistant.ask("How much debris is in Gaza?")
    )

    assert result.validation.is_valid
    assert not result.validation.has_evidence
    assert result.validation.requires_clarification


def test_priority_guard_recovery(setup):
    assistant, provider, client, session = setup

    client.list_tools.return_value = MCP_TOOLS + [
        {
            "name": name,
            "description": "Return priority rankings.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer"},
                },
            },
        }
        for name in (
            "get_priority_ranking",
            "get_locality_priority_comparison",
        )
    ]

    wrong_call = ToolCall(
        name="get_priority_ranking",
        arguments={"limit": 5},
    )

    correct_call = ToolCall(
        name="get_locality_priority_comparison",
        arguments={"limit": 5},
    )

    provider.generate_with_tools.side_effect = [
        model_response(calls=[wrong_call]),
        model_response(calls=[correct_call]),
        model_response(text="Beit Lahiya: 60.48."),
    ]

    client.call_tool.return_value = {
        "results": [
            {
                "name_en": "Beit Lahiya",
                "mean_priority_score": 60.48,
            }
        ],
    }

    result = asyncio.run(
        assistant.ask(
            "ما التجمعات السكانية الأعلى أولوية؟"
        )
    )

    assert result.rounds == 3
    assert len(result.tool_results) == 2
    assert result.tool_results[0].is_error
    assert not result.tool_results[1].is_error

    client.call_tool.assert_awaited_once_with(
        session,
        "get_locality_priority_comparison",
        {"limit": 5},
    )

    assert result.validation.is_valid
    assert result.validation.has_evidence

    assert (
        "One or more tool executions failed."
        in result.validation.warnings
    )


# LLM-007: Geographic conversation context integration.


def geographic_resolution_payload(area_code):
    return {
        "status": "resolved",
        "matches": [
            {
                "area_type": "locality",
                "area_code": area_code,
            }
        ],
    }


def geographic_debris_call(area_code):
    return ToolCall(
        name="get_debris_by_area",
        arguments={
            "area_type": "locality",
            "area_code": area_code,
        },
    )

def seed_geographic_context(
    context,
    area_code,
    name="Jabalia",
):
    context.add_turn(
        ConversationTurn(
            question=f"Identify {name} locality.",
            answer="Location identified.",
            tool_calls=(
                resolve_call(name, "locality"),
            ),
            tool_results=(
                ToolResult(
                    name="resolve_location",
                    result=geographic_resolution_payload(
                        area_code
                    ),
                ),
            ),
        )
    )

@pytest.mark.parametrize(
    "question",
    [
        "How much debris is there?",
        "طيب كم كمية الركام فيها؟",
    ],
)
def test_geographic_follow_up_execution(setup, question):
    assistant, provider, client, session = setup
    context = ConversationContext()

    seed_geographic_context(context, "MOCK_001")

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[geographic_debris_call("MOCK_001")]
        ),
        model_response(text="Analysis completed."),
    ]

    client.call_tool.return_value = {
        "debris_tonnes": 100,
    }

    result = asyncio.run(
        assistant.ask(question, context=context)
    )

    client.call_tool.assert_awaited_once_with(
        session,
        "get_debris_by_area",
        {
            "area_type": "locality",
            "area_code": "MOCK_001",
        },
    )

    assert not result.tool_results[0].is_error
    assert context.geographic_context.active_area.area_code == (
        "MOCK_001"
    )


def test_geographic_context_sent_to_model(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext()

    seed_geographic_context(context, "MOCK_001")

    contents = assistant._build_conversation_contents(
        "What about its population?",
        context,
    )

    context_text = next(
        part.text
        for part in contents[-1].parts
        if part.text
        and part.text.startswith(
            "Verified geographic context"
        )
    )

    payload = json.loads(
        context_text.split("\n", 1)[1]
    )

    assert payload["status"] == "resolved"
    assert payload["requires_clarification"] is False
    assert payload["areas"] == [
        {
            "area_type": "locality",
            "area_code": "MOCK_001",
        }
    ]


def test_geographic_switch_replaces_context(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext()

    seed_geographic_context(context, "MOCK_001")

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[resolve_call("Rafah")]
        ),
        model_response(
            calls=[geographic_debris_call("MOCK_002")]
        ),
        model_response(text="Rafah analysis completed."),
    ]

    client.call_tool.side_effect = [
        geographic_resolution_payload("MOCK_002"),
        {"debris_tonnes": 200},
    ]

    result = asyncio.run(
        assistant.ask(
            "What about Rafah locality?",
            context=context,
        )
    )

    assert client.call_tool.await_count == 2

    assert all(
        not item.is_error
        for item in result.tool_results
    )

    assert context.geographic_context.active_area.area_code == (
        "MOCK_002"
    )


def test_stale_geographic_identifier_blocked(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext()

    seed_geographic_context(
        context, "MOCK_001", "Jabalia"
    )

    seed_geographic_context(
        context, "MOCK_002", "Rafah"
    )

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[geographic_debris_call("MOCK_001")]
        ),
        model_response(text="Location verification needed."),
    ]

    result = asyncio.run(
        assistant.ask(
            "How much debris is there?",
            context=context,
        )
    )

    client.call_tool.assert_not_called()

    assert result.tool_results[0].is_error

    assert "current geographic context" in (
        result.tool_results[0].result["error"]
    )


def test_unresolved_context_blocks_next_turn(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext()

    seed_geographic_context(context, "MOCK_001")

    context.add_turn(
        ConversationTurn(
            question="What about Gaza?",
            answer="Which Gaza location?",
            tool_calls=(
                resolve_call("Gaza"),
            ),
            tool_results=(
                ToolResult(
                    name="resolve_location",
                    result={
                        "status": "ambiguous",
                        "matches": [],
                    },
                ),
            ),
        )
    )
    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[geographic_debris_call("MOCK_001")]
        ),
        model_response(text="Please clarify the location."),
    ]

    result = asyncio.run(
        assistant.ask(
            "How much debris is there?",
            context=context,
        )
    )

    client.call_tool.assert_not_called()

    assert result.tool_results[0].is_error

    assert "Geographic context is unresolved" in (
        result.tool_results[0].result["error"]
    )

    assert context.geographic_context.status == "ambiguous"


def test_geographic_clarification_recovery(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="What about Gaza?",
            answer="Which Gaza location?",
            tool_calls=(
                resolve_call("Gaza"),
            ),
            tool_results=(
                ToolResult(
                    name="resolve_location",
                    result={"status": "ambiguous"},
                ),
            ),
        )
    )
    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[resolve_call("Gaza", "locality")]
        ),
        model_response(
            calls=[geographic_debris_call("MOCK_003")]
        ),
        model_response(text="Analysis completed."),
    ]

    client.call_tool.side_effect = [
        geographic_resolution_payload("MOCK_003"),
        {"debris_tonnes": 300},
    ]

    result = asyncio.run(
        assistant.ask(
            "I mean Gaza locality.",
            context=context,
        )
    )

    assert client.call_tool.await_count == 2

    assert all(
        not item.is_error
        for item in result.tool_results
    )

    assert context.geographic_context.status == "resolved"
    assert context.geographic_context.active_area.area_code == (
        "MOCK_003"
    )


def test_geographic_provenance_survives_truncation(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext(max_turns=1)

    seed_geographic_context(context, "MOCK_001")

    context.add_turn(
        ConversationTurn(
            question="Thank you.",
            answer="You're welcome.",
        )
    )

    assert context.turn_count == 1
    assert context.latest_turn.tool_results == ()

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[geographic_debris_call("MOCK_001")]
        ),
        model_response(text="Analysis completed."),
    ]

    client.call_tool.return_value = {
        "debris_tonnes": 100,
    }

    result = asyncio.run(
        assistant.ask(
            "How much debris is there?",
            context=context,
        )
    )

    assert client.call_tool.await_count == 1
    assert not result.tool_results[0].is_error


def test_multiple_geographic_areas_execution(setup):
    assistant, provider, client, _ = setup
    context = ConversationContext()

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[
                resolve_call("Jabalia"),
                resolve_call("Rafah"),
            ]
        ),
        model_response(
            calls=[
                geographic_debris_call("MOCK_001"),
                geographic_debris_call("MOCK_002"),
            ]
        ),
        model_response(text="Comparison completed."),
    ]

    client.call_tool.side_effect = [
        geographic_resolution_payload("MOCK_001"),
        geographic_resolution_payload("MOCK_002"),
        {"debris_tonnes": 100},
        {"debris_tonnes": 200},
    ]

    result = asyncio.run(
        assistant.ask(
            "Compare Jabalia and Rafah localities.",
            context=context,
        )
    )

    assert client.call_tool.await_count == 4

    assert all(
        not item.is_error
        for item in result.tool_results
    )

    assert context.geographic_context.status == "multiple"
    assert context.geographic_context.active_area is None

    assert {
        area.area_code
        for area in context.geographic_context.areas
    } == {"MOCK_001", "MOCK_002"}



# --------------------------------------------------
# Grounding integration — LLM-009
# --------------------------------------------------


@pytest.mark.parametrize(
    "question,generated_answer,expected_fallback",
    [
        (
            "How much debris is there?",
            "There are 999999 tonnes.",
            "could not be obtained",
        ),
        (
            "كم كمية الركام؟",
            "كمية الركام 999999 طن.",
            "تعذر الحصول",
        ),
    ],
)
def test_grounding_replaces_unsupported_answer(
    setup,
    question,
    generated_answer,
    expected_fallback,
):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text=generated_answer),
    ]

    client.call_tool.return_value = {
        "debris_tonnes": None,
    }

    context = ConversationContext()

    result = asyncio.run(
        assistant.ask(question, context=context)
    )

    assert "999999" not in result.answer
    assert expected_fallback in result.answer
    assert result.validation.is_valid
    assert not result.validation.has_evidence
    assert client.call_tool.await_count == 1

    # The unsupported answer must not enter history.
    assert context.latest_turn.answer == result.answer
    assert "999999" not in context.latest_turn.answer


def test_grounding_preserves_zero_analysis(setup):
    assistant, provider, client, session = setup

    answer = "The estimated quantity is zero tonnes."

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text=answer),
    ]

    client.call_tool.return_value = {
        "debris_tonnes": 0,
    }

    result = asyncio.run(
        assistant.ask("How much debris is there?")
    )

    assert result.answer == answer
    assert result.validation.has_evidence
    assert client.call_tool.await_count == 1


def test_grounding_after_successful_location_resolution(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[resolve_call("Jabalia")]),
        model_response(calls=[debris_call()]),
        model_response(text="Jabalia contains 999999 tonnes."),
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
        {"debris_tonnes": None},
    ]

    result = asyncio.run(
        assistant.ask("How much debris is in Jabalia?")
    )

    assert "999999" not in result.answer
    assert "could not be obtained" in result.answer
    assert client.call_tool.await_count == 2
    assert not result.validation.has_evidence


@pytest.mark.parametrize(
    "question,generated_answer,expected_fallback",
    [
        (
            "How much debris is there?",
            "There are 999999 tonnes.",
            "Relevant spatial results were not obtained",
        ),
        (
            "كم كمية الركام؟",
            "كمية الركام 999999 طن.",
            "لم يتم الحصول",
        ),
    ],
)
def test_spatial_routing_rejects_answer_without_tools(
    setup,
    question,
    generated_answer,
    expected_fallback,
):
    assistant, provider, client, session = setup

    provider.generate_with_tools.return_value = (
        model_response(text=generated_answer)
    )

    result = asyncio.run(
        assistant.ask(question)
    )

    assert "999999" not in result.answer
    assert expected_fallback in result.answer
    assert result.validation.is_valid
    assert not result.validation.has_evidence
    assert not result.validation.requires_clarification
    assert result.tool_results == ()

    assert (
        "Required spatial tool evidence was not obtained."
        in result.validation.warnings
    )

    client.call_tool.assert_not_called()


def test_spatial_routing_rejects_unrelated_tool(
    setup,
):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(
            text="There are 999999 damaged buildings."
        ),
    ]

    client.call_tool.return_value = {
        "total_known_debris_tonnes": 5000,
    }

    result = asyncio.run(
        assistant.ask("How many buildings are damaged?")
    )

    assert "999999" not in result.answer
    assert "Relevant spatial results" in result.answer
    assert not result.validation.has_evidence
    assert len(result.tool_results) == 1


@pytest.mark.parametrize("quantity", [0, 5000])
def test_spatial_routing_accepts_relevant_tool(
    setup,
    quantity,
):
    assistant, provider, client, session = setup

    answer = f"There are {quantity} tonnes of debris."

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text=answer),
    ]

    client.call_tool.return_value = {
        "total_known_debris_tonnes": quantity,
    }

    result = asyncio.run(
        assistant.ask("How much debris is there?")
    )

    assert result.answer == answer
    assert result.validation.is_valid
    assert result.validation.has_evidence

    assert (
        "Required spatial tool evidence was not obtained."
        not in result.validation.warnings
    )


def test_spatial_routing_preserves_general_conversation(
    setup,
):
    assistant, provider, client, session = setup

    answer = "Hello! How can I help you?"

    provider.generate_with_tools.return_value = (
        model_response(text=answer)
    )

    result = asyncio.run(
        assistant.ask("Hello")
    )

    assert result.answer == answer

    assert (
        "Required spatial tool evidence was not obtained."
        not in result.validation.warnings
    )

    client.call_tool.assert_not_called()


def test_spatial_routing_guidance_reaches_provider(
    setup,
):
    assistant, provider, client, session = setup

    provider.generate_with_tools.return_value = (
        model_response(text="Analysis unavailable.")
    )

    asyncio.run(
        assistant.ask("How much debris is there?")
    )

    instruction = (
        provider.generate_with_tools
        .call_args.kwargs["system_instruction"]
    )

    assert "Spatial routing guidance" in instruction
    assert "get_debris_statistics" in instruction
    assert "get_debris_by_area" in instruction


def test_spatial_routing_stores_grounded_answer(
    setup,
):
    assistant, provider, client, session = setup

    provider.generate_with_tools.return_value = (
        model_response(
            text="There are 999999 tonnes of debris."
        )
    )

    context = ConversationContext()

    result = asyncio.run(
        assistant.ask(
            "How much debris is there?",
            context=context,
        )
    )

    assert "999999" not in result.answer
    assert "Relevant spatial results" in result.answer
    assert not result.validation.has_evidence

    assert context.turns[-1].answer == result.answer


@pytest.mark.parametrize(
    "previous_question,question,expected_tool",
    [
        (
            "How much debris is in Jabalia?",
            "What about Rafah?",
            "get_debris_by_area",
        ),
        (
            "Show damaged buildings",
            "And the roads?",
            "get_road_damage",
        ),
        (
            "Show population near debris",
            "What about Rafah?",
            "get_population_near_debris",
        ),
        (
            "كم كمية الركام في جباليا؟",
            "وماذا عن رفح؟",
            "get_debris_by_area",
        ),
    ],
)
def test_contextual_routing_guidance_reaches_provider(
    setup,
    previous_question,
    question,
    expected_tool,
):
    assistant, provider, client, session = setup

    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question=previous_question,
            answer="Previous analysis response.",
        )
    )

    provider.generate_with_tools.return_value = (
        model_response(text="Analysis unavailable.")
    )

    asyncio.run(
        assistant.ask(
            question,
            context=context,
        )
    )

    instruction = (
        provider.generate_with_tools
        .call_args.kwargs["system_instruction"]
    )

    assert "Contextual spatial routing guidance" in instruction
    assert expected_tool in instruction
    assert "different geographic area" in instruction
    assert "advisory, not mandatory" in instruction


def test_contextual_routing_ignores_general_conversation(
    setup,
):
    assistant, provider, client, session = setup

    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="How much debris is in Jabalia?",
            answer="Previous analysis response.",
        )
    )

    provider.generate_with_tools.return_value = (
        model_response(text="You're welcome!")
    )

    result = asyncio.run(
        assistant.ask(
            "Thank you",
            context=context,
        )
    )

    instruction = (
        provider.generate_with_tools
        .call_args.kwargs["system_instruction"]
    )

    assert "Contextual spatial routing guidance" not in instruction
    assert result.answer == "You're welcome!"


def test_contextual_routing_without_history(
    setup,
):
    assistant, provider, client, session = setup

    provider.generate_with_tools.return_value = (
        model_response(
            text="Could you clarify your request?"
        )
    )

    asyncio.run(
        assistant.ask("What about Rafah?")
    )

    instruction = (
        provider.generate_with_tools
        .call_args.kwargs["system_instruction"]
    )

    assert "Contextual spatial routing guidance" not in instruction


def test_contextual_routing_preserves_direct_guidance(
    setup,
):
    assistant, provider, client, session = setup

    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="Show damaged buildings",
            answer="Previous analysis response.",
        )
    )

    provider.generate_with_tools.return_value = (
        model_response(text="Analysis unavailable.")
    )

    asyncio.run(
        assistant.ask(
            "How much debris is there?",
            context=context,
        )
    )

    instruction = (
        provider.generate_with_tools
        .call_args.kwargs["system_instruction"]
    )

    assert "Spatial routing guidance for the current question" in instruction
    assert "get_debris_statistics" in instruction
    assert "Contextual spatial routing guidance" not in instruction



def test_historical_reuse_guidance_reaches_provider(setup):
    assistant, provider, client, session = setup

    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="How much debris is there?",
            answer="The total is 5000 tonnes.",
            tool_calls=(
                statistics_call(),
            ),
            tool_results=(
                ToolResult(
                    name="get_debris_statistics",
                    result={
                        "total_known_debris_tonnes": 5000
                    },
                ),
            ),
        )
    )

    provider.generate_with_tools.return_value = (
        model_response(
            text="The previous result was 5000 tonnes."
        )
    )

    result = asyncio.run(
        assistant.ask(
            "Repeat the result",
            context=context,
        )
    )

    instruction = (
        provider.generate_with_tools
        .call_args.kwargs["system_instruction"]
    )

    assert "Historical spatial evidence guidance" in instruction
    assert "relevant historical spatial evidence" in instruction
    assert result.answer == (
        "The previous result was 5000 tonnes."
    )

    client.call_tool.assert_not_called()


def test_historical_reuse_guidance_without_evidence(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.return_value = (
        model_response(
            text="No previous result is available."
        )
    )

    asyncio.run(
        assistant.ask(
            "Repeat the result",
            context=ConversationContext(),
        )
    )

    instruction = (
        provider.generate_with_tools
        .call_args.kwargs["system_instruction"]
    )

    assert "No eligible spatial evidence" in instruction


def test_historical_reuse_guidance_ignores_new_question(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.return_value = (
        model_response(text="Could you clarify?")
    )

    asyncio.run(
        assistant.ask(
            "What about Rafah?",
            context=ConversationContext(),
        )
    )

    instruction = (
        provider.generate_with_tools
        .call_args.kwargs["system_instruction"]
    )

    assert "Historical spatial evidence guidance" not in instruction


def test_contextual_follow_up_executes_spatial_tool(setup):
    assistant, provider, client, session = setup

    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="How much debris is there?",
            answer="The total is 5000 tonnes.",
            tool_calls=(statistics_call(),),
            tool_results=(
                ToolResult(
                    name="get_debris_statistics",
                    result={
                        "total_known_debris_tonnes": 5000
                    },
                ),
            ),
        )
    )

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text="The total is 6000 tonnes."),
    ]

    client.call_tool.return_value = {
        "total_known_debris_tonnes": 6000
    }

    result = asyncio.run(
        assistant.ask(
            "What about the debris?",
            context=context,
        )
    )

    assert result.validation.is_valid
    assert result.validation.has_evidence
    assert result.answer == "The total is 6000 tonnes."
    assert context.turn_count == 2

    client.call_tool.assert_called_once()


def test_contextual_follow_up_handles_unavailable_analysis(
    setup,
):
    assistant, provider, client, session = setup

    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="How much debris is there?",
            answer="The total is 5000 tonnes.",
            tool_calls=(statistics_call(),),
            tool_results=(
                ToolResult(
                    name="get_debris_statistics",
                    result={
                        "total_known_debris_tonnes": 5000
                    },
                ),
            ),
        )
    )

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text="The total is 5000 tonnes."),
    ]

    client.call_tool.return_value = {
        "total_known_debris_tonnes": None
    }

    result = asyncio.run(
        assistant.ask(
            "What about the debris?",
            context=context,
        )
    )

    assert not result.validation.has_evidence
    assert "5000" not in result.answer
    assert context.latest_turn.answer == result.answer


def test_contextual_arabic_follow_up_executes_tool(setup):
    assistant, provider, client, session = setup

    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="كم كمية الركام؟",
            answer="كمية الركام 5000 طن.",
            tool_calls=(statistics_call(),),
            tool_results=(
                ToolResult(
                    name="get_debris_statistics",
                    result={
                        "total_known_debris_tonnes": 5000
                    },
                ),
            ),
        )
    )

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text="كمية الركام 6000 طن."),
    ]

    client.call_tool.return_value = {
        "total_known_debris_tonnes": 6000
    }

    result = asyncio.run(
        assistant.ask(
            "وماذا عن الركام؟",
            context=context,
        )
    )

    assert result.validation.is_valid
    assert result.validation.has_evidence
    assert result.answer == "كمية الركام 6000 طن."
    assert context.turn_count == 2


def test_contextual_new_location_requests_resolution(setup):
    assistant, provider, client, session = setup

    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="How much debris is in Jabalia?",
            answer="Previous analysis response.",
            tool_calls=(resolve_call("Jabalia"),),
            tool_results=(
                ToolResult(
                    name="resolve_location",
                    result={
                        "status": "resolved",
                        "matches": [
                            {
                                "area_type": "locality",
                                "area_code": "test-jabalia",
                            }
                        ],
                    },
                ),
            ),
        )
    )

    provider.generate_with_tools.side_effect = [
        model_response(calls=[resolve_call("Rafah")]),
        model_response(
            text="The requested location needs clarification."
        ),
    ]

    client.call_tool.return_value = {
        "status": "ambiguous",
        "matches": [],
    }

    result = asyncio.run(
        assistant.ask(
            "What about Rafah?",
            context=context,
        )
    )

    assert result.validation.requires_clarification
    assert not result.validation.has_evidence
    assert context.geographic_context.status == "ambiguous"
    assert context.geographic_context.active_area is None

    client.call_tool.assert_called_once()

def test_orchestrator_collects_analysis_results(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text="The total debris is 5000 tonnes."),
    ]

    client.call_tool.return_value = {
        "total_known_debris_tonnes": 5000,
    }

    result = asyncio.run(
        assistant.ask(
            "How much debris is there in the Gaza Strip?"
        )
    )

    assert len(result.analyses) == 1

    analysis = result.analyses[0]

    assert analysis.analysis_id == "analysis-1"
    assert analysis.tool_name == "get_debris_statistics"
    assert analysis.status == "available"
    assert analysis.result == {
        "total_known_debris_tonnes": 5000,
    }

    assert result.analysis_coverage.status == "complete"

def test_orchestrator_detects_partial_analysis_coverage(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text="The total debris is 5000 tonnes."),
    ]

    client.call_tool.return_value = {
        "total_known_debris_tonnes": 5000,
    }

    result = asyncio.run(
        assistant.ask(
            "Show debris and damaged buildings "
            "in the Gaza Strip."
        )
    )

    assert len(result.analyses) == 1

    coverage = result.analysis_coverage

    assert coverage.status == "partial"
    assert coverage.covered_requirements == ("debris",)
    assert coverage.missing_requirements == ("buildings",)
    assert "The total debris is 5000 tonnes." in result.answer

    assert (
        "Not all requested analysis results"
        in result.answer
    )

    assert result.validation.is_valid
    assert result.validation.has_evidence

    assert (
        "Only partial analysis coverage was obtained."
        in result.validation.warnings
    )


def test_orchestrator_does_not_infer_factory_suitability_from_debris(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(
            text="A suitable factory site is Area X."
        ),
    ]
    client.call_tool.return_value = {
        "total_known_debris_tonnes": 5000,
    }

    result = asyncio.run(
        assistant.ask(
            "Where is a suitable site for a debris recycling factory?"
        )
    )

    assert result.analysis_coverage.status == "partial"
    assert result.analysis_coverage.missing_requirements == (
        "factory_siting",
    )
    assert "Area X" not in result.answer
    assert "do not assess recycling-factory" in result.answer
    assert result.validation.is_valid
    assert result.validation.has_evidence
    assert (
        "Factory or recycling-site suitability is not assessed "
        "by the available tools."
        in result.validation.warnings
    )


def test_orchestrator_ordinary_chat_has_no_analyses(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.return_value = (
        model_response(text="Hello! How can I help you?")
    )

    result = asyncio.run(
        assistant.ask("Hello")
    )

    assert result.analyses == ()
    assert result.analysis_coverage.status == "undetermined"

    client.call_tool.assert_not_called()

def test_orchestrator_detects_unavailable_analysis(setup):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(calls=[statistics_call()]),
        model_response(text="Debris statistics are unavailable."),
    ]

    client.call_tool.return_value = {}

    result = asyncio.run(
        assistant.ask(
            "How much debris is there in the Gaza Strip?"
        )
    )

    assert len(result.analyses) == 1
    assert result.analyses[0].status == "unavailable"

    coverage = result.analysis_coverage

    assert coverage.status == "unavailable"
    assert coverage.covered_requirements == ()
    assert coverage.missing_requirements == ("debris",)

@pytest.mark.parametrize(
    "available_codes,expected_status",
    [
        (
            ("test-jabalia", "test-rafah"),
            "complete",
        ),
        (
            ("test-jabalia",),
            "partial",
        ),
        (
            ("test-rafah",),
            "partial",
        ),
        (
            (),
            "unavailable",
        ),
    ],
)
@pytest.mark.parametrize(
    "question,partial_notice",
    [
        (
            "Compare debris quantities in Jabalia and Rafah.",
            "Not all requested analysis results",
        ),
        (
            "قارن كمية الركام بين جباليا ورفح.",
            "لم يتم الحصول على جميع نتائج",
        ),
    ],
)
def test_orchestrator_multiple_geographic_areas(
    setup,
    available_codes,
    expected_status,
    question,
    partial_notice,
):
    assistant, provider, client, session = setup

    analysis_calls = [
        ToolCall(
            name="get_debris_by_area",
            arguments={
                "area_type": "locality",
                "area_code": code,
            },
        )
        for code in (
            "test-jabalia",
            "test-rafah",
        )
    ]

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[
                resolve_call("Jabalia"),
                resolve_call("Rafah"),
            ]
        ),
        model_response(calls=analysis_calls),
        model_response(
            text="Here are the available debris results."
        ),
    ]

    client.call_tool.side_effect = [
        {
            "status": "resolved",
            "matches": [
                {
                    "area_type": "locality",
                    "area_code": "test-jabalia",
                },
            ],
        },
        {
            "status": "resolved",
            "matches": [
                {
                    "area_type": "locality",
                    "area_code": "test-rafah",
                },
            ],
        },
        *[
            {"debris_tonnes": 5000}
            if code in available_codes
            else {}
            for code in (
                "test-jabalia",
                "test-rafah",
            )
        ],
    ]

    result = asyncio.run(
        assistant.ask(question)
    )

    assert result.validation.is_valid
    assert len(result.analyses) == 2

    assert result.analysis_coverage.status == expected_status

    assert result.analyses[0].area.area_code == (
        "test-jabalia"
    )

    assert result.analyses[1].area.area_code == (
        "test-rafah"
    )

    assert result.analysis_coverage.covered_requirements == tuple(
        f"debris:locality:{code}"
        for code in (
            "test-jabalia",
            "test-rafah",
        )
        if code in available_codes
    )

    assert result.analysis_coverage.missing_requirements == tuple(
        f"debris:locality:{code}"
        for code in (
            "test-jabalia",
            "test-rafah",
        )
        if code not in available_codes
    )

    assert result.validation.has_evidence == bool(
        available_codes
    )

    assert client.call_tool.call_count == 4

    if expected_status == "partial":
        assert partial_notice in result.answer

def test_multiple_area_comparison_requires_clarification(
    setup,
):
    assistant, provider, client, session = setup

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[
                resolve_call("Jabalia"),
                resolve_call("Rafah"),
            ]
        ),
        model_response(
            text="Please clarify the intended Rafah area."
        ),
    ]

    client.call_tool.side_effect = [
        {
            "status": "resolved",
            "matches": [
                {
                    "area_type": "locality",
                    "area_code": "test-jabalia",
                },
            ],
        },
        {
            "status": "ambiguous",
            "matches": [],
        },
    ]

    result = asyncio.run(
        assistant.ask(
            "Compare debris quantities "
            "in Jabalia and Rafah."
        )
    )

    assert result.validation.is_valid
    assert result.validation.requires_clarification
    assert not result.validation.has_evidence
    assert result.analyses == ()

    assert client.call_tool.call_count == 2

    assert (
        "Not all requested analysis results"
        not in result.answer
    )


@pytest.mark.parametrize(
    "building_payload,expected_status",
    [
        ({"total_buildings": 120}, "complete"),
        ({}, "partial"),
    ],
)
def test_orchestrator_multiple_analysis_types(
    setup,
    building_payload,
    expected_status,
):
    assistant, provider, client, session = setup

    building_call = ToolCall(
        name="get_building_damage",
        arguments={
            "group_by": "damage_class",
        },
    )
    client.list_tools.return_value = [
        *MCP_TOOLS,
        {
            "name": "get_building_damage",
            "description": "Return building damage statistics.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "group_by": {
                        "type": "string",
                        "enum": [
                            "damage_class",
                            "governorate",
                            "municipality",
                        ],
                    },
                },
            },
        },
    ]

    provider.generate_with_tools.side_effect = [
        model_response(
            calls=[
                statistics_call(),
                building_call,
            ]
        ),
        model_response(
            text="Here are the available analysis results."
        ),
    ]

    client.call_tool.side_effect = [
        {"total_known_debris_tonnes": 5000},
        building_payload,
    ]

    result = asyncio.run(
        assistant.ask(
            "Show debris and damaged buildings "
            "in the Gaza Strip."
        )
    )

    assert result.validation.is_valid
    assert result.validation.has_evidence
    assert len(result.analyses) == 2

    assert result.analyses[0].tool_name == (
        "get_debris_statistics"
    )

    assert result.analyses[1].tool_name == (
        "get_building_damage"
    )

    assert result.analyses[0].status == "available"

    assert result.analyses[1].status == (
        "available" if building_payload else "unavailable"
    )

    assert result.analysis_coverage.status == expected_status

    assert client.call_tool.call_count == 2



def test_strip_road_exposure_recovers_missing_calls_and_separates_distances(setup):
    assistant, provider, client, _ = setup
    question = (
        "Analyze road exposure to debris across the Gaza Strip. Report the number and total "
        "length of affected road segments, provide a breakdown by road type, explain the "
        "methodology and limitations, and show the supported results on the map."
    )
    client.list_tools.return_value = MCP_TOOLS + [
        {"name": "find_nearby_features", "description": "Proximity",
         "inputSchema": {"type": "object", "properties": {"target_layer": {"type": "string"}},
                         "required": ["target_layer"]}},
        {"name": "get_road_damage", "description": "Roads",
         "inputSchema": {"type": "object", "properties": {}}},
    ]
    provider.generate_with_tools.side_effect = [
        model_response(text="No data."), model_response(text="All roads are affected."),
    ]
    client.call_tool.side_effect = [
        {"target_layer": "unosat_roads_gaza", "source_layer": "unep_debris_gaza",
         "distance_m": 500, "matched_features": 3, "returned_features": 2},
        {"distance_m": 100, "length_unit": "metres", "total_road_segments": 10,
         "total_road_length_m": 1234.56, "by_road_type": [
             {"road_type": "primary", "road_count": 10, "total_length_m": 1234.56},
         ]},
    ]
    result = asyncio.run(assistant.ask(question))
    assert result.analysis_coverage.status == "complete"
    assert result.validation.has_evidence
    assert [c.name for c in result.tool_calls] == ["find_nearby_features", "get_road_damage"]
    assert "500 m" in result.answer and "3 road segments" in result.answer
    assert "100 m" in result.answer and "| primary | 10 | 1,234.56 |" in result.answer
    assert "All roads are affected" not in result.answer
    assert "does not calculate total length" in result.answer
