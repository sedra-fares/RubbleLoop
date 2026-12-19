
"""Tests for the public assistant request and response schemas."""

import pytest

from pydantic import ValidationError

from rubbleloop.llm.assistant_schemas import (
    AssistantRequest,
    AssistantResponse,
    AssistantValidationResponse,
    AssistantErrorResponse,
        AssistantAnalysis,
    AssistantAnalysisCoverage,
)


@pytest.fixture
def valid_response():
    return {
        "success": True,
        "session_id": "session-001",
        "answer": "Estimated debris quantity.",
        "model": "test-model",
        "provider": "gemini",
        "tools_used": [
            "resolve_location",
            "get_debris_by_area",
        ],
        "rounds": 3,
        "validation": AssistantValidationResponse(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    }


# --------------------------------------------------
# Request validation
# --------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "How much debris is in Jabalia?",
        "كم كمية الركام في جباليا؟",
        "Hello",
        "a" * 4000,
    ],
)
def test_valid_question(question):
    request = AssistantRequest(question=question)

    assert request.question == question
    assert request.session_id is None


def test_request_normalizes_question():
    request = AssistantRequest(
        question="  Hello  "
    )

    assert request.question == "Hello"


def test_request_normalizes_session_id():
    request = AssistantRequest(
        question="Hello",
        session_id="  session-001  ",
    )

    assert request.session_id == "session-001"


@pytest.mark.parametrize(
    "question",
    [
        "",
        " ",
        "\n\t",
        None,
        123,
        True,
        [],
        {},
        "a" * 4001,
    ],
)
def test_invalid_question(question):
    with pytest.raises(ValidationError):
        AssistantRequest(question=question)


@pytest.mark.parametrize(
    "session_id",
    [
        "",
        "   ",
        "\n\t",
        123,
        True,
        [],
        {},
        "a" * 129,
    ],
)
def test_invalid_session_id(session_id):
    with pytest.raises(ValidationError):
        AssistantRequest(
            question="Hello",
            session_id=session_id,
        )


def test_maximum_session_id_length():
    request = AssistantRequest(
        question="Hello",
        session_id="a" * 128,
    )

    assert len(request.session_id) == 128


def test_missing_question():
    with pytest.raises(ValidationError):
        AssistantRequest()


def test_unexpected_request_field():
    with pytest.raises(ValidationError):
        AssistantRequest(
            question="Hello",
            unexpected=True,
        )


# --------------------------------------------------
# Validation metadata
# --------------------------------------------------


def test_validation_metadata():
    validation = AssistantValidationResponse(
        is_valid=True,
        has_evidence=True,
        requires_clarification=False,
    )

    assert validation.is_valid
    assert validation.has_evidence
    assert not validation.requires_clarification
    assert validation.warnings == []


def test_clarification_metadata():
    validation = AssistantValidationResponse(
        is_valid=True,
        has_evidence=False,
        requires_clarification=True,
        warnings=[
            "Geographic clarification is required."
        ],
    )

    assert validation.requires_clarification
    assert not validation.has_evidence
    assert len(validation.warnings) == 1


def test_warning_lists_are_independent():
    first = AssistantValidationResponse(
        is_valid=True,
        has_evidence=False,
        requires_clarification=False,
    )

    second = AssistantValidationResponse(
        is_valid=True,
        has_evidence=False,
        requires_clarification=False,
    )

    first.warnings.append("Example warning")

    assert second.warnings == []


@pytest.mark.parametrize(
    "field",
    [
        "is_valid",
        "has_evidence",
        "requires_clarification",
    ],
)
def test_validation_requires_strict_booleans(field):
    values = {
        "is_valid": True,
        "has_evidence": True,
        "requires_clarification": False,
    }

    values[field] = "true"

    with pytest.raises(ValidationError):
        AssistantValidationResponse(**values)


def test_validation_rejects_invalid_warnings():
    with pytest.raises(ValidationError):
        AssistantValidationResponse(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
            warnings=[123],
        )


# --------------------------------------------------
# Error responses
# --------------------------------------------------


@pytest.mark.parametrize(
    "code",
    [
        "invalid_question",
        "invalid_session",
        "session_limit",
        "rate_limit",
        "timeout",
        "service_unavailable",
        "processing_limit",
        "configuration_error",
        "internal_error",
    ],
)
def test_supported_error_codes(code):
    error = AssistantErrorResponse(
        code=code,
        message="Example error.",
        retryable=False,
    )

    assert error.code == code


def test_unknown_error_code():
    with pytest.raises(ValidationError):
        AssistantErrorResponse(
            code="unknown_error",
            message="Example error.",
            retryable=False,
        )


def test_empty_error_message():
    with pytest.raises(ValidationError):
        AssistantErrorResponse(
            code="internal_error",
            message="",
            retryable=False,
        )


def test_error_requires_strict_retryable_boolean():
    with pytest.raises(ValidationError):
        AssistantErrorResponse(
            code="timeout",
            message="Request timed out.",
            retryable="true",
        )


def test_unexpected_error_field():
    with pytest.raises(ValidationError):
        AssistantErrorResponse(
            code="internal_error",
            message="Example error.",
            retryable=False,
            unexpected=True,
        )


# --------------------------------------------------
# Successful responses
# --------------------------------------------------


def test_successful_response(valid_response):
    response = AssistantResponse(**valid_response)

    assert response.success
    assert response.session_id == "session-001"
    assert response.error is None
    assert response.rounds == 3
    assert response.validation.has_evidence


@pytest.mark.parametrize(
    "field",
    [
        "session_id",
        "answer",
        "model",
        "provider",
        "validation",
        "rounds",
    ],
)
def test_success_requires_metadata(
    valid_response,
    field,
):
    valid_response.pop(field)

    with pytest.raises(ValidationError):
        AssistantResponse(**valid_response)


@pytest.mark.parametrize(
    "field",
    [
        "session_id",
        "answer",
        "model",
        "provider",
    ],
)
@pytest.mark.parametrize(
    "value",
    ["", "   ", "\n\t"],
)
def test_success_rejects_blank_metadata(
    valid_response,
    field,
    value,
):
    valid_response[field] = value

    with pytest.raises(ValidationError):
        AssistantResponse(**valid_response)


def test_success_rejects_error(valid_response):
    valid_response["error"] = AssistantErrorResponse(
        code="internal_error",
        message="Example error.",
        retryable=False,
    )

    with pytest.raises(ValidationError):
        AssistantResponse(**valid_response)


def test_success_rejects_invalid_validation(
    valid_response,
):
    valid_response["validation"] = (
        AssistantValidationResponse(
            is_valid=False,
            has_evidence=False,
            requires_clarification=False,
        )
    )

    with pytest.raises(ValidationError):
        AssistantResponse(**valid_response)


@pytest.mark.parametrize(
    "rounds",
    [0, -1, True, "3", 1.5],
)
def test_invalid_success_rounds(
    valid_response,
    rounds,
):
    valid_response["rounds"] = rounds

    with pytest.raises(ValidationError):
        AssistantResponse(**valid_response)


def test_success_without_tools(valid_response):
    valid_response["tools_used"] = []

    valid_response["validation"] = (
        AssistantValidationResponse(
            is_valid=True,
            has_evidence=False,
            requires_clarification=False,
        )
    )

    response = AssistantResponse(**valid_response)

    assert response.success
    assert response.tools_used == []
    assert not response.validation.has_evidence


def test_success_with_clarification(valid_response):
    valid_response["validation"] = (
        AssistantValidationResponse(
            is_valid=True,
            has_evidence=False,
            requires_clarification=True,
        )
    )

    response = AssistantResponse(**valid_response)

    assert response.success
    assert response.validation.requires_clarification


def test_invalid_tool_names_type(valid_response):
    valid_response["tools_used"] = [123]

    with pytest.raises(ValidationError):
        AssistantResponse(**valid_response)


# --------------------------------------------------
# Failed responses
# --------------------------------------------------


def test_failed_response():
    response = AssistantResponse(
        success=False,
        error=AssistantErrorResponse(
            code="timeout",
            message="Request timed out.",
            retryable=True,
        ),
    )

    assert not response.success
    assert response.answer is None
    assert response.validation is None
    assert response.rounds == 0
    assert response.tools_used == []
    assert response.error.retryable


def test_failed_response_retains_session_id():
    response = AssistantResponse(
        success=False,
        session_id="session-001",
        error=AssistantErrorResponse(
            code="rate_limit",
            message="Please try again later.",
            retryable=True,
        ),
    )

    assert response.session_id == "session-001"


def test_failed_response_requires_error():
    with pytest.raises(ValidationError):
        AssistantResponse(success=False)


def test_failed_response_rejects_answer():
    with pytest.raises(ValidationError):
        AssistantResponse(
            success=False,
            answer="Unexpected answer",
            error=AssistantErrorResponse(
                code="internal_error",
                message="Example error.",
                retryable=False,
            ),
        )


def test_response_requires_strict_success_boolean():
    with pytest.raises(ValidationError):
        AssistantResponse(success="false")


# --------------------------------------------------
# Serialization and public contract
# --------------------------------------------------


def test_response_json_serialization(valid_response):
    response = AssistantResponse(**valid_response)

    payload = response.model_dump(mode="json")

    assert payload["success"] is True
    assert payload["session_id"] == "session-001"
    assert payload["validation"]["is_valid"] is True
    assert payload["error"] is None


def test_response_json_roundtrip(valid_response):
    response = AssistantResponse(**valid_response)

    restored = AssistantResponse.model_validate_json(
        response.model_dump_json()
    )

    assert restored == response


def test_arabic_response_serialization(valid_response):
    valid_response["answer"] = (
        "كمية الركام المقدرة في جباليا"
    )

    response = AssistantResponse(**valid_response)

    restored = AssistantResponse.model_validate_json(
        response.model_dump_json()
    )

    assert restored.answer == valid_response["answer"]


def test_public_response_excludes_raw_tool_results(
    valid_response,
):
    response = AssistantResponse(**valid_response)

    payload = response.model_dump(mode="json")

    assert "tool_results" not in payload
    assert "tool_calls" not in payload
    assert "api_key" not in payload
    assert "context" not in payload


def test_response_rejects_unexpected_fields(
    valid_response,
):
    valid_response["tool_results"] = []

    with pytest.raises(ValidationError):
        AssistantResponse(**valid_response)


def test_request_json_schema():
    schema = AssistantRequest.model_json_schema()

    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert "question" in schema["required"]
    assert "session_id" in schema["properties"]

    assert (
        schema["properties"]["question"]["maxLength"]
        == 4000
    )


def test_response_json_schema():
    schema = AssistantResponse.model_json_schema()

    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False

    assert "success" in schema["required"]
    assert "answer" in schema["properties"]
    assert "error" in schema["properties"]
    assert "validation" in schema["properties"]

# --------------------------------------------------
# Spatial visualization contracts — LLM-005
# --------------------------------------------------


def test_response_without_visualization(valid_response):
    response = AssistantResponse(**valid_response)

    assert response.visualization is None


def test_response_with_visualization(valid_response):
    response = AssistantResponse(
        **valid_response,
        visualization={
            "areas": [
                {
                    "area_type": "locality",
                    "area_code": "MOCK_001",
                    "name": "Jabalia",
                }
            ],
            "metrics": [
                {
                    "label": "Total debris",
                    "value": 5000,
                    "unit": "tonnes",
                }
            ],
            "layers": [
                {
                    "layer_name": "unep_debris_gaza",
                    "id_field": "source_fid",
                    "feature_ids": ["1", "2"],
                }
            ],
            "limitations": ["Synthetic example."],
        },
    )

    assert response.visualization is not None
    assert response.visualization.areas[0].area_code == "MOCK_001"
    assert response.visualization.metrics[0].value == 5000
    assert response.visualization.layers[0].feature_ids == ["1", "2"]


@pytest.mark.parametrize("value", [None, 0, 5000.5])
def test_visualization_preserves_metric_values(
    valid_response,
    value,
):
    response = AssistantResponse(
        **valid_response,
        visualization={
            "metrics": [
                {
                    "label": "Debris",
                    "value": value,
                    "unit": "tonnes",
                }
            ]
        },
    )

    assert response.visualization.metrics[0].value == value


def test_failed_response_rejects_visualization():
    with pytest.raises(ValidationError):
        AssistantResponse(
            success=False,
            error=AssistantErrorResponse(
                code="internal_error",
                message="Example error.",
                retryable=False,
            ),
            visualization={},
        )


@pytest.mark.parametrize(
    "has_evidence,requires_clarification",
    [
        (False, False),
        (True, True),
        (False, True),
    ],
)
def test_visualization_requires_validated_evidence(
    valid_response,
    has_evidence,
    requires_clarification,
):
    valid_response["validation"] = (
        AssistantValidationResponse(
            is_valid=True,
            has_evidence=has_evidence,
            requires_clarification=requires_clarification,
        )
    )

    with pytest.raises(ValidationError):
        AssistantResponse(
            **valid_response,
            visualization={},
        )


def test_visualization_rejects_unknown_fields(valid_response):
    with pytest.raises(ValidationError):
        AssistantResponse(
            **valid_response,
            visualization={"unexpected": True},
        )


def test_visualization_json_round_trip(valid_response):
    response = AssistantResponse(
        **valid_response,
        visualization={
            "metrics": [
                {
                    "label": "Debris",
                    "value": None,
                    "unit": "tonnes",
                }
            ]
        },
    )

    restored = AssistantResponse.model_validate_json(
        response.model_dump_json()
    )

    assert restored == response
    assert restored.visualization.metrics[0].value is None

@pytest.mark.parametrize(
    "status",
    ["available", "unavailable", "failed"],
)
def test_supported_analysis_statuses(status):
    analysis = AssistantAnalysis(
        analysis_id="analysis-1",
        tool_name="get_debris_statistics",
        status=status,
    )

    assert analysis.status == status

def test_rejects_unknown_analysis_status():
    with pytest.raises(ValidationError):
        AssistantAnalysis(
            analysis_id="analysis-1",
            tool_name="get_debris_statistics",
            status="unknown",
        )

@pytest.mark.parametrize(
    "status",
    ["unavailable", "failed"],
)
@pytest.mark.parametrize(
    "metadata",
    [
        {
            "metrics": [
                {
                    "label": "Debris",
                    "value": 5000,
                    "unit": "tonnes",
                }
            ]
        },
        {
            "layers": [
                {
                    "layer_name": "unep_debris_gaza",
                    "id_field": "source_fid",
                    "feature_ids": ["1"],
                }
            ]
        },
    ],
)
def test_unavailable_analysis_rejects_spatial_results(
    status,
    metadata,
):
    with pytest.raises(ValidationError):
        AssistantAnalysis(
            analysis_id="analysis-1",
            tool_name="get_debris_statistics",
            status=status,
            **metadata,
        )

def test_available_analysis_requires_evidence(
    valid_response,
):
    valid_response["validation"] = (
        AssistantValidationResponse(
            is_valid=True,
            has_evidence=False,
            requires_clarification=False,
        )
    )

    with pytest.raises(ValidationError):
        AssistantResponse(
            **valid_response,
            analyses=[
                {
                    "analysis_id": "analysis-1",
                    "tool_name": "get_debris_statistics",
                    "status": "available",
                }
            ],
        )

def test_clarification_blocks_analysis_metadata(
    valid_response,
):
    valid_response["validation"] = (
        AssistantValidationResponse(
            is_valid=True,
            has_evidence=False,
            requires_clarification=True,
        )
    )

    with pytest.raises(ValidationError):
        AssistantResponse(
            **valid_response,
            analyses=[
                {
                    "analysis_id": "analysis-1",
                    "tool_name": "get_debris_by_area",
                    "status": "unavailable",
                }
            ],
        )

def test_failed_response_rejects_analysis_metadata():
    with pytest.raises(ValidationError):
        AssistantResponse(
            success=False,
            error=AssistantErrorResponse(
                code="internal_error",
                message="Example error.",
                retryable=False,
            ),
            analysis_coverage=AssistantAnalysisCoverage(
                status="unavailable",
                missing_requirements=["debris"],
            ),
        )

def test_multiple_analysis_json_round_trip(
    valid_response,
):
    response = AssistantResponse(
        **valid_response,
        analyses=[
            {
                "analysis_id": "analysis-1",
                "tool_name": "get_debris_statistics",
                "status": "available",
                "metrics": [
                    {
                        "label": "Debris",
                        "value": 0,
                        "unit": "tonnes",
                    },
                    {
                        "label": "Unknown debris",
                        "value": None,
                        "unit": "tonnes",
                    },
                ],
            },
            {
                "analysis_id": "analysis-2",
                "tool_name": "get_building_damage",
                "status": "failed",
            },
        ],
        analysis_coverage={
            "status": "partial",
            "covered_requirements": ["debris"],
            "missing_requirements": ["buildings"],
        },
    )

    restored = AssistantResponse.model_validate_json(
        response.model_dump_json()
    )

    assert restored == response
    assert len(restored.analyses) == 2
    assert restored.analyses[0].metrics[0].value == 0
    assert restored.analyses[0].metrics[1].value is None
    assert restored.analysis_coverage.status == "partial"


@pytest.mark.parametrize(
    "status,covered,missing",
    [
        ("complete", ["debris"], []),
        ("partial", ["debris"], ["buildings"]),
        ("unavailable", [], ["debris"]),
        ("undetermined", [], []),
    ],
)
def test_valid_analysis_coverage_states(
    status,
    covered,
    missing,
):
    coverage = AssistantAnalysisCoverage(
        status=status,
        covered_requirements=covered,
        missing_requirements=missing,
    )

    assert coverage.status == status
    assert coverage.covered_requirements == covered
    assert coverage.missing_requirements == missing

@pytest.mark.parametrize(
    "status,covered,missing",
    [
        ("complete", [], []),
        ("complete", ["debris"], ["buildings"]),
        ("partial", [], ["debris"]),
        ("partial", ["debris"], []),
        ("partial", [], []),
        ("unavailable", ["debris"], []),
        ("unavailable", [], []),
        ("undetermined", ["debris"], []),
        ("undetermined", [], ["debris"]),
        ("complete", ["debris", "debris"], []),
        ("unavailable", [], ["debris", "debris"]),
        ("partial", ["debris"], ["debris"]),
    ],
)
def test_rejects_inconsistent_analysis_coverage(
    status,
    covered,
    missing,
):
    with pytest.raises(ValidationError):
        AssistantAnalysisCoverage(
            status=status,
            covered_requirements=covered,
            missing_requirements=missing,
        )

def test_response_rejects_duplicate_analysis_ids(
    valid_response,
):
    with pytest.raises(
        ValidationError,
        match="Analysis identifiers must be unique",
    ):
        AssistantResponse(
            **valid_response,
            analyses=[
                {
                    "analysis_id": "analysis-1",
                    "tool_name": "get_debris_statistics",
                    "status": "available",
                },
                {
                    "analysis_id": "analysis-1",
                    "tool_name": "get_building_damage",
                    "status": "available",
                },
            ],
        )


@pytest.mark.parametrize(
    "status,covered,missing",
    [
        ("complete", ["debris"], []),
        ("partial", ["debris"], ["buildings"]),
    ],
)
def test_analysis_coverage_requires_evidence(
    valid_response,
    status,
    covered,
    missing,
):
    valid_response["validation"] = (
        AssistantValidationResponse(
            is_valid=True,
            has_evidence=False,
            requires_clarification=False,
        )
    )

    with pytest.raises(
        ValidationError,
        match="Complete or partial coverage requires evidence",
    ):
        AssistantResponse(
            **valid_response,
            analysis_coverage={
                "status": status,
                "covered_requirements": covered,
                "missing_requirements": missing,
            },
        )
