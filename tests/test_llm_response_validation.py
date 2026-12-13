
"""Tests for assistant response validation."""

import pytest

from rubbleloop.llm.provider import ToolResult
from rubbleloop.llm.response_validation import (
    ResponseValidation,
    is_usable_evidence,
    validate_response,
)


def make_result(
    name="get_debris_statistics",
    payload=None,
    is_error=False,
):
    return ToolResult(
        name=name,
        result=(
            payload if payload is not None
            else {"total_debris_tonnes": 100}
        ),
        is_error=is_error,
    )


@pytest.mark.parametrize(
    "answer",
    ["", "   ", "\n\t", None, 123],
)
def test_invalid_answer(answer):
    validation = validate_response(answer)

    assert validation.is_valid is False
    assert validation.has_evidence is False
    assert validation.requires_clarification is False
    assert "Assistant response is empty." in validation.warnings


def test_successful_result_is_usable():
    assert is_usable_evidence(make_result())


def test_failed_result_is_not_usable():
    assert not is_usable_evidence(
        make_result(is_error=True)
    )


def test_empty_result_is_not_usable():
    assert not is_usable_evidence(
        make_result(payload={})
    )


def test_health_check_is_not_evidence():
    assert not is_usable_evidence(
        make_result(
            name="health_check",
            payload={"status": "ok"},
        )
    )


@pytest.mark.parametrize(
    "status,expected",
    [
        ("resolved", True),
        ("ambiguous", False),
        ("not_found", False),
        ("unknown", False),
        (None, False),
    ],
)
def test_location_evidence(status, expected):
    result = make_result(
        name="resolve_location",
        payload={"status": status},
    )

    assert is_usable_evidence(result) is expected


def test_grounded_response():
    validation = validate_response(
        "The estimated debris quantity is 100 tonnes.",
        tool_results=(make_result(),),
    )

    assert validation == ResponseValidation(
        is_valid=True,
        has_evidence=True,
        requires_clarification=False,
        warnings=(),
    )


def test_general_conversation():
    validation = validate_response("Hello!")

    assert validation.is_valid is True
    assert validation.has_evidence is False
    assert validation.requires_clarification is False

    assert (
        "No supporting MCP evidence is available."
        in validation.warnings
    )


@pytest.mark.parametrize(
    "status",
    ["ambiguous", "not_found", "unknown"],
)
def test_geographic_clarification(status):
    validation = validate_response(
        "Please clarify the location.",
        tool_results=(
            make_result(
                name="resolve_location",
                payload={"status": status},
            ),
        ),
    )

    assert validation.is_valid is True
    assert validation.has_evidence is False
    assert validation.requires_clarification is True

    assert validation.warnings == (
        "Geographic clarification is required.",
    )


def test_resolved_location_does_not_require_clarification():
    validation = validate_response(
        "Jabalia was identified.",
        tool_results=(
            make_result(
                name="resolve_location",
                payload={"status": "resolved"},
            ),
        ),
    )

    assert validation.has_evidence is True
    assert validation.requires_clarification is False
    assert validation.warnings == ()


def test_failed_location_resolution():
    validation = validate_response(
        "Please verify the location.",
        tool_results=(
            make_result(
                name="resolve_location",
                payload={"error": "Resolution failed"},
                is_error=True,
            ),
        ),
    )

    assert validation.requires_clarification is True
    assert validation.has_evidence is False

    assert (
        "Geographic clarification is required."
        in validation.warnings
    )

    assert (
        "One or more tool executions failed."
        in validation.warnings
    )


def test_failed_analysis_tool():
    validation = validate_response(
        "The requested statistics are unavailable.",
        tool_results=(
            make_result(
                payload={"error": "Execution failed"},
                is_error=True,
            ),
        ),
    )

    assert validation.is_valid is True
    assert validation.has_evidence is False

    assert validation.warnings == (
        "One or more tool executions failed.",
        "No supporting MCP evidence is available.",
    )


def test_recovery_after_rejected_tool():
    validation = validate_response(
        "Beit Lahiya has the highest mean priority score.",
        tool_results=(
            make_result(
                name="get_priority_ranking",
                payload={"error": "Incorrect scope"},
                is_error=True,
            ),
            make_result(
                name="get_locality_priority_comparison",
                payload={"mean_priority_score": 60.48},
            ),
        ),
    )

    assert validation.is_valid is True
    assert validation.has_evidence is True
    assert validation.requires_clarification is False

    assert validation.warnings == (
        "One or more tool executions failed.",
    )


def test_historical_evidence():
    validation = validate_response(
        "The previous estimate was 100 tonnes.",
        historical_evidence=[
            {
                "tool_results": [
                    {
                        "tool_name": "get_debris_statistics",
                        "result": {
                            "total_debris_tonnes": 100
                        },
                    }
                ]
            }
        ],
    )

    assert validation.is_valid is True
    assert validation.has_evidence is True
    assert validation.warnings == ()


@pytest.mark.parametrize(
    "history",
    [None, [], [{}], [{"tool_results": []}]],
)
def test_empty_historical_evidence(history):
    validation = validate_response(
        "Example answer.",
        historical_evidence=history,
    )

    assert validation.has_evidence is False


def test_historical_health_check_excluded():
    validation = validate_response(
        "Example answer.",
        historical_evidence=[
            {
                "tool_results": [
                    {
                        "tool_name": "health_check",
                        "result": {"status": "ok"},
                    }
                ]
            }
        ],
    )

    assert validation.has_evidence is False


def test_historical_unresolved_location_excluded():
    validation = validate_response(
        "Example answer.",
        historical_evidence=[
            {
                "tool_results": [
                    {
                        "tool_name": "resolve_location",
                        "result": {"status": "ambiguous"},
                    }
                ]
            }
        ],
    )

    assert validation.has_evidence is False


def test_current_ambiguity_with_historical_evidence():
    validation = validate_response(
        "Which Gaza location do you mean?",
        tool_results=(
            make_result(
                name="resolve_location",
                payload={"status": "ambiguous"},
            ),
        ),
        historical_evidence=[
            {
                "tool_results": [
                    {
                        "tool_name": "get_debris_statistics",
                        "result": {
                            "total_debris_tonnes": 100
                        },
                    }
                ]
            }
        ],
    )

    assert validation.has_evidence is True
    assert validation.requires_clarification is True

    assert (
        "Geographic clarification is required."
        in validation.warnings
    )
