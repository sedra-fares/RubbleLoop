
"""Tests for assistant response validation."""

import pytest

from rubbleloop.llm.provider import ToolResult
from rubbleloop.llm.response_validation import (
    ResponseValidation,
    is_usable_evidence,
    is_analytical_evidence,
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
    "status, expected_clarification",
    [
        ("ambiguous", True),
        ("not_found", False),
        ("unknown", True),
    ],
)
def test_geographic_clarification(status, expected_clarification):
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
    assert validation.requires_clarification is expected_clarification
    if expected_clarification:
        assert validation.warnings == (
            "Geographic clarification is required.",
        )
    else:
        assert validation.warnings == (
            "The requested geographic location was not found.",
        )


def test_malformed_location_payload_requires_clarification():
    validation = validate_response(
        "Please clarify the location.",
        tool_results=(
            make_result(
                name="resolve_location",
                payload=None,
            ),
        ),
    )

    assert validation.requires_clarification is True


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

    assert validation.has_evidence is False
    assert validation.requires_clarification is True

    assert (
        "Geographic clarification is required."
        in validation.warnings
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"debris_tonnes": None},
        {"results": []},
        {"summary": {}},
        {"value": ""},
        {"value": "   "},
        {"debris_tonnes": float("nan")},
        {"debris_tonnes": float("inf")},
        {"debris_tonnes": float("-inf")},
        {"error": "Data unavailable"},
        {"status": "failed"},
        {"status": "unavailable"},
        {"status": "error"},
        {"status": "not_found"},
        {"results": [{"debris_tonnes": None}]},
    ],
)
def test_unusable_evidence_payload(payload):
    assert not is_usable_evidence(
        make_result(payload=payload)
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"debris_tonnes": 0},
        {"debris_tonnes": 0.0},
        {"debris_tonnes": 100},
        {"summary": {"debris_tonnes": 100}},
        {"results": [{"debris_tonnes": 100}]},
        {"results": [{"debris_tonnes": 0}]},
        {"count": 0},
        {"available": False},
    ],
)
def test_usable_evidence_payload(payload):
    assert is_usable_evidence(
        make_result(payload=payload)
    )


def test_error_payload_with_numeric_value():
    result = make_result(
        payload={
            "error": "Analysis failed",
            "debris_tonnes": 100,
        }
    )

    assert not is_usable_evidence(result)


def test_missing_data_is_not_zero():
    missing = make_result(
        payload={"debris_tonnes": None}
    )

    zero = make_result(
        payload={"debris_tonnes": 0}
    )

    assert not is_usable_evidence(missing)
    assert is_usable_evidence(zero)



@pytest.mark.parametrize(
    "name,payload",
    [
        ("health_check", {"status": "ok"}),
        ("resolve_location", {"status": "resolved"}),
        ("get_area_geometry", {"area_code": "MOCK_001"}),
        ("get_area_relationships", {"matched_areas": 5}),
    ],
)
def test_non_analytical_evidence(name, payload):
    assert not is_analytical_evidence(
        make_result(name=name, payload=payload)
    )


@pytest.mark.parametrize(
    "name,payload",
    [
        ("get_debris_statistics", {"debris_tonnes": 100}),
        ("get_debris_by_area", {"debris_tonnes": 0}),
        ("get_building_damage", {"damaged_buildings": 50}),
        ("get_road_damage", {"damaged_length_m": 200}),
        ("get_locality_population", {"population": 5000}),
        ("get_priority_ranking", {"priority_score": 75}),
    ],
)
def test_analytical_evidence(name, payload):
    assert is_analytical_evidence(
        make_result(name=name, payload=payload)
    )


def test_failed_analysis_is_not_analytical_evidence():
    assert not is_analytical_evidence(
        make_result(is_error=True)
    )


def test_missing_analysis_is_not_analytical_evidence():
    assert not is_analytical_evidence(
        make_result(payload={"debris_tonnes": None})
    )


def test_location_evidence_is_not_analytical_evidence():
    result = make_result(
        name="resolve_location",
        payload={"status": "resolved"},
    )

    assert is_usable_evidence(result)
    assert not is_analytical_evidence(result)



def test_failed_current_analysis_does_not_reuse_history():
    validation = validate_response(
        "The requested analysis is unavailable.",
        tool_results=(
            make_result(
                payload={"error": "Analysis failed"},
                is_error=True,
            ),
        ),
        historical_evidence=[
            {
                "tool_results": [
                    {
                        "tool_name": "get_debris_statistics",
                        "result": {
                            "total_debris_tonnes": 100,
                        },
                    }
                ]
            }
        ],
    )

    assert validation.is_valid
    assert not validation.has_evidence


def test_missing_current_analysis_does_not_reuse_history():
    validation = validate_response(
        "The requested data is unavailable.",
        tool_results=(
            make_result(
                payload={"debris_tonnes": None},
            ),
        ),
        historical_evidence=[
            {
                "tool_results": [
                    {
                        "tool_name": "get_debris_statistics",
                        "result": {
                            "total_debris_tonnes": 100,
                        },
                    }
                ]
            }
        ],
    )

    assert not validation.has_evidence



@pytest.mark.parametrize(
    "payload,is_error",
    [
        ({"debris_tonnes": None}, False),
        ({"error": "Analysis failed"}, True),
        ({"status": "unavailable"}, False),
        ({"results": []}, False),
    ],
)
def test_location_evidence_cannot_support_failed_analysis(
    payload,
    is_error,
):
    validation = validate_response(
        "The requested analysis is unavailable.",
        tool_results=(
            make_result(
                name="resolve_location",
                payload={"status": "resolved"},
            ),
            make_result(
                name="get_debris_by_area",
                payload=payload,
                is_error=is_error,
            ),
        ),
    )

    assert validation.is_valid
    assert not validation.has_evidence
    assert not validation.requires_clarification


def test_location_with_successful_analysis_has_evidence():
    validation = validate_response(
        "The estimated debris quantity is 100 tonnes.",
        tool_results=(
            make_result(
                name="resolve_location",
                payload={"status": "resolved"},
            ),
            make_result(
                name="get_debris_by_area",
                payload={"debris_tonnes": 100},
            ),
        ),
    )

    assert validation.is_valid
    assert validation.has_evidence
