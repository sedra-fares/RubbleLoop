
"""Tests for deterministic assistant grounding safeguards."""

import pytest

from rubbleloop.llm.grounding import apply_grounding_fallback
from rubbleloop.llm.provider import ToolResult


def make_result(
    name="get_debris_statistics",
    payload=None,
    is_error=False,
):
    return ToolResult(
        name=name,
        result=(
            payload
            if payload is not None
            else {"debris_tonnes": 100}
        ),
        is_error=is_error,
    )


def test_general_conversation_preserved():
    assert apply_grounding_fallback(
        question="Hello",
        answer="Hello! How can I help?",
    ) == "Hello! How can I help?"


def test_successful_analysis_preserved():
    answer = "The estimated debris quantity is 100 tonnes."

    assert apply_grounding_fallback(
        question="How much debris is there?",
        answer=answer,
        tool_results=(make_result(),),
    ) == answer


def test_zero_value_analysis_preserved():
    answer = "The estimated quantity is zero tonnes."

    assert apply_grounding_fallback(
        question="How much debris is there?",
        answer=answer,
        tool_results=(
            make_result(payload={"debris_tonnes": 0}),
        ),
    ) == answer


def test_location_only_answer_preserved():
    answer = "Jabalia was identified."

    assert apply_grounding_fallback(
        question="Where is Jabalia?",
        answer=answer,
        tool_results=(
            make_result(
                name="resolve_location",
                payload={"status": "resolved"},
            ),
        ),
    ) == answer


@pytest.mark.parametrize(
    "payload,is_error",
    [
        ({"error": "Analysis failed"}, True),
        ({"debris_tonnes": None}, False),
        ({}, False),
        ({"results": []}, False),
        ({"status": "unavailable"}, False),
    ],
)
def test_unsupported_analysis_replaced(payload, is_error):
    answer = apply_grounding_fallback(
        question="How much debris is there?",
        answer="There are 999999 tonnes.",
        tool_results=(
            make_result(
                payload=payload,
                is_error=is_error,
            ),
        ),
    )

    assert "999999" not in answer
    assert "could not be obtained" in answer


def test_arabic_fallback():
    answer = apply_grounding_fallback(
        question="كم كمية الركام في جباليا؟",
        answer="كمية الركام 999999 طن.",
        tool_results=(
            make_result(is_error=True),
        ),
    )

    assert "999999" not in answer
    assert "تعذر الحصول" in answer


def test_location_resolution_cannot_replace_analysis():
    answer = apply_grounding_fallback(
        question="How much debris is in Jabalia?",
        answer="Jabalia contains 999999 tonnes.",
        tool_results=(
            make_result(
                name="resolve_location",
                payload={"status": "resolved"},
            ),
            make_result(
                name="get_debris_by_area",
                payload={"error": "Analysis failed"},
                is_error=True,
            ),
        ),
    )

    assert "999999" not in answer
    assert "could not be obtained" in answer


def test_successful_recovery_preserved():
    answer = "The estimated quantity is 100 tonnes."

    assert apply_grounding_fallback(
        question="How much debris is there?",
        answer=answer,
        tool_results=(
            make_result(is_error=True),
            make_result(),
        ),
    ) == answer


def test_health_check_does_not_support_analysis():
    answer = apply_grounding_fallback(
        question="How much debris is there?",
        answer="There are 999999 tonnes.",
        tool_results=(
            make_result(
                name="health_check",
                payload={"status": "ok"},
            ),
            make_result(is_error=True),
        ),
    )

    assert "999999" not in answer
    assert "could not be obtained" in answer
