
"""Tests for assistant conversation context."""

import pytest

from rubbleloop.llm.conversation import (
    ConversationContext,
    ConversationTurn,
)
from rubbleloop.llm.provider import ToolCall, ToolResult


def make_turn(question="Question", answer="Answer"):
    return ConversationTurn(
        question=question,
        answer=answer,
    )


def test_new_context_is_empty():
    context = ConversationContext()

    assert context.turns == ()
    assert context.turn_count == 0
    assert context.latest_turn is None


@pytest.mark.parametrize(
    "max_turns",
    [0, -1, 1.5, True, "5", None],
)
def test_invalid_max_turns(max_turns):
    with pytest.raises(ValueError):
        ConversationContext(max_turns=max_turns)


def test_add_turn():
    context = ConversationContext()
    turn = make_turn()

    context.add_turn(turn)

    assert context.turn_count == 1
    assert context.latest_turn == turn
    assert context.turns == (turn,)


def test_turn_order_is_preserved():
    context = ConversationContext()

    first = make_turn("First")
    second = make_turn("Second")

    context.add_turn(first)
    context.add_turn(second)

    assert context.turns == (first, second)


def test_context_retains_latest_turns():
    context = ConversationContext(max_turns=2)

    context.add_turn(make_turn("First"))
    context.add_turn(make_turn("Second"))
    context.add_turn(make_turn("Third"))

    assert context.turn_count == 2

    assert [
        turn.question for turn in context.turns
    ] == ["Second", "Third"]


def test_single_turn_context():
    context = ConversationContext(max_turns=1)

    context.add_turn(make_turn("First"))
    context.add_turn(make_turn("Second"))

    assert context.turn_count == 1
    assert context.latest_turn.question == "Second"


def test_clear_context():
    context = ConversationContext()
    context.add_turn(make_turn())

    context.clear()

    assert context.turn_count == 0
    assert context.turns == ()
    assert context.latest_turn is None


@pytest.mark.parametrize(
    "question,answer",
    [
        ("", "Answer"),
        ("   ", "Answer"),
        ("Question", ""),
        ("Question", "   "),
    ],
)
def test_blank_turn_rejected(question, answer):
    context = ConversationContext()

    with pytest.raises(ValueError):
        context.add_turn(make_turn(question, answer))


def test_invalid_turn_type():
    context = ConversationContext()

    with pytest.raises((TypeError, ValueError)):
        context.add_turn("Not a conversation turn")


def test_tool_evidence_is_preserved():
    context = ConversationContext()

    call = ToolCall(
        name="get_debris_statistics",
        arguments={},
    )

    result = ToolResult(
        name="get_debris_statistics",
        result={"total_debris_tonnes": 100},
    )

    context.add_turn(
        ConversationTurn(
            question="How much debris?",
            answer="100 tonnes.",
            tool_calls=(call,),
            tool_results=(result,),
        )
    )

    assert context.latest_turn.tool_calls == (call,)
    assert context.latest_turn.tool_results == (result,)


def test_input_mutation_does_not_change_context():
    context = ConversationContext()

    payload = {"total_debris_tonnes": 100}

    turn = ConversationTurn(
        question="Question",
        answer="Answer",
        tool_results=(
            ToolResult(
                name="get_debris_statistics",
                result=payload,
            ),
        ),
    )

    context.add_turn(turn)

    payload["total_debris_tonnes"] = 999

    assert (
        context.latest_turn.tool_results[0]
        .result["total_debris_tonnes"]
        == 100
    )


@pytest.mark.parametrize(
    "accessor",
    ["turns", "latest_turn"],
)
def test_returned_evidence_cannot_modify_context(accessor):
    context = ConversationContext()

    context.add_turn(
        ConversationTurn(
            question="Question",
            answer="Answer",
            tool_results=(
                ToolResult(
                    name="get_debris_statistics",
                    result={"total_debris_tonnes": 100},
                ),
            ),
        )
    )

    returned = getattr(context, accessor)

    if accessor == "turns":
        returned = returned[0]

    returned.tool_results[0].result[
        "total_debris_tonnes"
    ] = 999

    assert (
        context.latest_turn.tool_results[0]
        .result["total_debris_tonnes"]
        == 100
    )
