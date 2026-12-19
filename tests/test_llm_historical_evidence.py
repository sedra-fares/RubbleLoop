
"""Tests for historical MCP evidence extraction."""

import pytest

from rubbleloop.llm.conversation import (
    ConversationContext,
    ConversationTurn,
)
from rubbleloop.llm.historical_evidence import (
    build_historical_evidence,
)
from rubbleloop.llm.provider import ToolCall, ToolResult


def add_evidence_turn(
    context,
    name="get_debris_statistics",
    payload=None,
    arguments=None,
    question="How much debris?",
    is_error=False,
):
    context.add_turn(
        ConversationTurn(
            question=question,
            answer="Example answer.",
            tool_calls=(
                ToolCall(
                    name=name,
                    arguments=arguments or {},
                ),
            ),
            tool_results=(
                ToolResult(
                    name=name,
                    result=(
                        payload if payload is not None
                        else {"total_debris_tonnes": 100}
                    ),
                    is_error=is_error,
                ),
            ),
        )
    )


def test_no_context():
    assert build_historical_evidence(None) == []


def test_empty_context():
    assert build_historical_evidence(
        ConversationContext()
    ) == []


@pytest.mark.parametrize(
    "max_turns",
    [0, -1, True, 1.5, "5", None],
)
def test_invalid_turn_limit(max_turns):
    with pytest.raises(ValueError):
        build_historical_evidence(
            ConversationContext(),
            max_turns=max_turns,
        )


def test_successful_evidence_extracted():
    context = ConversationContext()
    add_evidence_turn(context)

    evidence = build_historical_evidence(context)

    assert len(evidence) == 1

    assert evidence[0]["question"] == "How much debris?"

    assert (
        evidence[0]["evidence_type"]
        == "historical_mcp_results"
    )

    assert evidence[0]["tool_results"] == [
        {
            "tool_name": "get_debris_statistics",
            "arguments": {},
            "result": {"total_debris_tonnes": 100},
        }
    ]


def test_exact_numeric_precision_preserved():
    context = ConversationContext()

    value = 6137698.827355617

    add_evidence_turn(
        context,
        payload={"debris_tonnes": value},
    )

    evidence = build_historical_evidence(context)

    assert (
        evidence[0]["tool_results"][0]
        ["result"]["debris_tonnes"]
        == value
    )


def test_tool_arguments_preserved():
    context = ConversationContext()

    arguments = {
        "area_type": "locality",
        "area_code": "24552790",
    }

    add_evidence_turn(
        context,
        name="get_debris_by_area",
        arguments=arguments,
    )

    evidence = build_historical_evidence(context)

    assert (
        evidence[0]["tool_results"][0]["arguments"]
        == arguments
    )


def test_failed_tool_excluded():
    context = ConversationContext()

    add_evidence_turn(
        context,
        payload={"error": "Execution failed"},
        is_error=True,
    )

    assert build_historical_evidence(context) == []


@pytest.mark.parametrize(
    "status",
    ["ambiguous", "not_found", "unknown"],
)
def test_unresolved_location_excluded(status):
    context = ConversationContext()

    add_evidence_turn(
        context,
        name="resolve_location",
        payload={"status": status},
    )

    assert build_historical_evidence(context) == []


def test_resolved_location_preserved():
    context = ConversationContext()

    payload = {
        "status": "resolved",
        "matches": [
            {
                "area_type": "locality",
                "area_code": "24552790",
            }
        ],
    }

    add_evidence_turn(
        context,
        name="resolve_location",
        payload=payload,
    )

    evidence = build_historical_evidence(context)

    assert (
        evidence[0]["tool_results"][0]["result"]
        == payload
    )


def test_turn_without_tools_excluded():
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="Hello",
            answer="Hello!",
        )
    )

    assert build_historical_evidence(context) == []


def test_generated_answer_not_used_as_evidence():
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="How much debris?",
            answer="There are 999999 tonnes.",
        )
    )

    assert build_historical_evidence(context) == []


def test_mismatched_tool_names_excluded():
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="Question",
            answer="Answer",
            tool_calls=(
                ToolCall(
                    name="get_debris_statistics",
                    arguments={},
                ),
            ),
            tool_results=(
                ToolResult(
                    name="get_building_damage",
                    result={"count": 100},
                ),
            ),
        )
    )

    assert build_historical_evidence(context) == []


def test_multiple_evidence_turns_preserved():
    context = ConversationContext()

    add_evidence_turn(
        context,
        question="First question",
    )

    add_evidence_turn(
        context,
        question="Second question",
    )

    evidence = build_historical_evidence(context)

    assert len(evidence) == 2

    assert [
        turn["question"] for turn in evidence
    ] == ["First question", "Second question"]


def test_default_history_limit():
    context = ConversationContext(max_turns=10)

    for index in range(8):
        add_evidence_turn(
            context,
            question=f"Question {index}",
        )

    evidence = build_historical_evidence(context)

    assert len(evidence) == 5
    assert evidence[0]["question"] == "Question 3"
    assert evidence[-1]["question"] == "Question 7"


def test_custom_history_limit():
    context = ConversationContext()

    for index in range(5):
        add_evidence_turn(
            context,
            question=f"Question {index}",
        )

    evidence = build_historical_evidence(
        context,
        max_turns=2,
    )

    assert len(evidence) == 2
    assert evidence[0]["question"] == "Question 3"


def test_historical_geometry_removed():
    context = ConversationContext()

    add_evidence_turn(
        context,
        name="get_area_geometry",
        payload={
            "area_code": "24552790",
            "geometry": {
                "type": "Polygon",
                "coordinates": [],
            },
        },
    )

    evidence = build_historical_evidence(context)
    payload = evidence[0]["tool_results"][0]["result"]

    assert "geometry" not in payload
    assert payload["area_code"] == "24552790"
    assert "llm_reduction_notes" in payload


def test_historical_records_reduced():
    context = ConversationContext()

    add_evidence_turn(
        context,
        payload={
            "results": list(range(50)),
            "total_available_areas": 50,
        },
    )

    evidence = build_historical_evidence(context)
    payload = evidence[0]["tool_results"][0]["result"]

    assert len(payload["results"]) == 20
    assert payload["total_available_areas"] == 50
    assert payload["llm_records_truncated"] is True


def test_original_context_preserved():
    context = ConversationContext()

    add_evidence_turn(
        context,
        payload={
            "results": list(range(50)),
            "geometry": {"coordinates": [1, 2]},
        },
    )

    build_historical_evidence(context)

    original = context.latest_turn.tool_results[0].result

    assert len(original["results"]) == 50
    assert "geometry" in original


def test_returned_evidence_is_independent():
    context = ConversationContext()
    add_evidence_turn(context)

    evidence = build_historical_evidence(context)

    evidence[0]["tool_results"][0]["result"][
        "total_debris_tonnes"
    ] = 999

    assert (
        context.latest_turn.tool_results[0]
        .result["total_debris_tonnes"]
        == 100
    )


def test_mixed_successful_and_failed_results():
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="Compare priority scores.",
            answer="Example answer.",
            tool_calls=(
                ToolCall(
                    name="get_priority_ranking",
                    arguments={},
                ),
                ToolCall(
                    name="get_locality_priority_comparison",
                    arguments={},
                ),
            ),
            tool_results=(
                ToolResult(
                    name="get_priority_ranking",
                    result={"error": "Incorrect scope"},
                    is_error=True,
                ),
                ToolResult(
                    name="get_locality_priority_comparison",
                    result={"score": 60.48},
                ),
            ),
        )
    )

    evidence = build_historical_evidence(context)

    assert len(evidence) == 1
    assert len(evidence[0]["tool_results"]) == 1

    assert (
        evidence[0]["tool_results"][0]["tool_name"]
        == "get_locality_priority_comparison"
    )


@pytest.mark.parametrize(
    "name,payload",
    [
        ("health_check", {"status": "ok"}),
        ("get_debris_statistics", {}),
        ("get_debris_statistics", {"debris_tonnes": None}),
        ("get_debris_statistics", {"error": "Unavailable"}),
        ("get_debris_statistics", {"status": "failed"}),
        ("get_debris_statistics", {"results": []}),
    ],
)
def test_unusable_historical_evidence_excluded(name, payload):
    context = ConversationContext()

    add_evidence_turn(
        context,
        name=name,
        payload=payload,
    )

    assert build_historical_evidence(context) == []


def test_zero_value_historical_evidence_preserved():
    context = ConversationContext()

    add_evidence_turn(
        context,
        payload={"debris_tonnes": 0},
    )

    evidence = build_historical_evidence(context)

    assert len(evidence) == 1
    assert (
        evidence[0]["tool_results"][0]
        ["result"]["debris_tonnes"]
        == 0
    )
