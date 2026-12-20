
"""Tests for the public RubbleLoop assistant service."""

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from rubbleloop.llm.multiple_analysis import (
    AnalysisArea,
    AnalysisResult,
    AnalysisCoverage,
)
import pytest

from rubbleloop.llm import (
    AssistantRequest,
    AssistantResponse,
    AssistantService,
    SessionManager,
    SessionNotFoundError,
)
from rubbleloop.llm.conversation import ConversationTurn
from rubbleloop.llm.orchestrator import AssistantResult
from rubbleloop.llm.provider import ToolCall, ToolResult
from rubbleloop.llm.response_validation import ResponseValidation
from rubbleloop.llm.safe_execution import SafeAssistantResult
from rubbleloop.llm.error_handling import AssistantError


MODULE = "rubbleloop.llm.assistant_service"


def make_result(question="Hello", **changes):
    result = AssistantResult(
        question=question,
        answer=f"Test answer for: {question}",
        model="test-model",
        provider="test-provider",
        tool_calls=(),
        tool_results=(),
        rounds=1,
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=False,
            requires_clarification=False,
        ),
    )

    return replace(result, **changes)


class FakeAssistant:

    def __init__(self):
        self.calls = []

    async def ask(self, question, *, context=None):
        self.calls.append(
            {
                "question": question,
                "previous_turns": context.turn_count,
            }
        )

        result = make_result(question)

        context.add_turn(
            ConversationTurn(
                question=question,
                answer=result.answer,
            )
        )

        return result


@pytest.fixture
def fake_assistant():
    return FakeAssistant()


@pytest.fixture
def service(fake_assistant):
    return AssistantService(
        assistant=fake_assistant,
        session_manager=SessionManager(
            max_sessions=3,
            max_turns=3,
        ),
    )


def ask(service, question="Hello", session_id=None):
    return asyncio.run(
        service.ask(
            AssistantRequest(
                question=question,
                session_id=session_id,
            )
        )
    )


def assert_error(response, code, retryable=None):
    assert isinstance(response, AssistantResponse)
    assert not response.success
    assert response.answer is None
    assert response.error is not None
    assert response.error.code == code

    if retryable is not None:
        assert response.error.retryable is retryable


# --------------------------------------------------
# Initialization
# --------------------------------------------------


def test_injected_assistant_is_ready(service):
    assert service.is_ready


def test_default_session_manager(fake_assistant):
    service = AssistantService(
        assistant=fake_assistant
    )

    assert isinstance(
        service.session_manager,
        SessionManager,
    )

    assert service.session_manager.max_sessions == 100


def test_custom_session_manager(fake_assistant):
    manager = SessionManager(max_sessions=5)

    service = AssistantService(
        assistant=fake_assistant,
        session_manager=manager,
    )

    assert service.session_manager is manager


def test_default_assistant_initialization():
    config = object()
    provider = object()
    orchestrator = FakeAssistant()

    with (
        patch(
            f"{MODULE}.load_llm_config",
            return_value=config,
        ) as load_config,
        patch(
            f"{MODULE}.GeminiProvider",
            return_value=provider,
        ) as create_provider,
        patch(
            f"{MODULE}.RubbleLoopOrchestrator",
            return_value=orchestrator,
        ) as create_orchestrator,
    ):
        service = AssistantService()

    assert service.is_ready

    load_config.assert_called_once_with()
    create_provider.assert_called_once_with(config)

    create_orchestrator.assert_called_once_with(
        provider=provider
    )


def test_injected_assistant_skips_configuration(
    fake_assistant,
):
    with patch(
        f"{MODULE}.load_llm_config"
    ) as load_config:
        service = AssistantService(
            assistant=fake_assistant
        )

    assert service.is_ready
    load_config.assert_not_called()


@pytest.mark.parametrize(
    "exception,code,retryable",
    [
        (
            ValueError("Missing configuration"),
            "configuration_error",
            False,
        ),
        (
            ConnectionError("Unavailable"),
            "service_unavailable",
            True,
        ),
        (
            TimeoutError("Timed out"),
            "timeout",
            True,
        ),
        (
            RuntimeError("Internal details"),
            "internal_error",
            False,
        ),
    ],
)
def test_initialization_failure(
    exception,
    code,
    retryable,
):
    with patch(
        f"{MODULE}.load_llm_config",
        side_effect=exception,
    ):
        service = AssistantService()

    assert not service.is_ready

    response = ask(service)

    assert_error(response, code, retryable)
    assert service.session_manager.session_count == 0


def test_provider_initialization_failure():
    with (
        patch(
            f"{MODULE}.load_llm_config",
            return_value=object(),
        ),
        patch(
            f"{MODULE}.GeminiProvider",
            side_effect=ConnectionError(
                "Provider unavailable"
            ),
        ),
    ):
        service = AssistantService()

    assert not service.is_ready

    assert_error(
        ask(service),
        "service_unavailable",
        True,
    )


def test_initialization_error_is_sanitized():
    with patch(
        f"{MODULE}.load_llm_config",
        side_effect=RuntimeError(
            "SECRET_INTERNAL_VALUE"
        ),
    ):
        service = AssistantService()

    response = ask(service)

    assert "SECRET_INTERNAL_VALUE" not in (
        response.model_dump_json()
    )


def test_initialization_error_localization():
    with patch(
        f"{MODULE}.load_llm_config",
        side_effect=ValueError("Missing key"),
    ):
        service = AssistantService()

    english = ask(service, "Hello")
    arabic = ask(service, "مرحبا")

    assert english.error.code == arabic.error.code
    assert english.error.message != arabic.error.message


# --------------------------------------------------
# Successful requests
# --------------------------------------------------


def test_successful_request(service):
    response = ask(service)

    assert response.success
    assert response.session_id
    assert response.answer == "Test answer for: Hello"
    assert response.model == "test-model"
    assert response.provider == "test-provider"
    assert response.rounds == 1
    assert response.error is None


def test_successful_validation_metadata(service):
    response = ask(service)

    assert response.validation.is_valid
    assert not response.validation.has_evidence
    assert not response.validation.requires_clarification


def test_request_creates_session(service):
    response = ask(service)

    assert service.session_manager.session_count == 1

    session = service.session_manager.get_session(
        response.session_id
    )

    assert session.context.turn_count == 1


def test_question_normalization(
    service,
    fake_assistant,
):
    ask(service, "  Hello  ")

    assert (
        fake_assistant.calls[0]["question"]
        == "Hello"
    )


def test_arabic_request(service):
    response = ask(
        service,
        "كم كمية الركام في جباليا؟",
    )

    assert response.success
    assert "جباليا" in response.answer


def test_followup_reuses_session(
    service,
    fake_assistant,
):
    async def scenario():
        first = await service.ask(
            AssistantRequest(
                question="First question"
            )
        )

        second = await service.ask(
            AssistantRequest(
                question="Follow-up question",
                session_id=first.session_id,
            )
        )

        assert second.success
        assert second.session_id == first.session_id

        assert (
            service.session_manager.session_count
            == 1
        )

        assert (
            fake_assistant.calls[1]["previous_turns"]
            == 1
        )

    asyncio.run(scenario())


def test_separate_conversations(
    service,
    fake_assistant,
):
    async def scenario():
        first = await service.ask(
            AssistantRequest(question="Jabalia")
        )

        second = await service.ask(
            AssistantRequest(question="Rafah")
        )

        assert first.session_id != second.session_id

        assert (
            fake_assistant.calls[1]["previous_turns"]
            == 0
        )

        first_session = (
            service.session_manager.get_session(
                first.session_id
            )
        )

        second_session = (
            service.session_manager.get_session(
                second.session_id
            )
        )

        assert (
            first_session.context.latest_turn.question
            == "Jabalia"
        )

        assert (
            second_session.context.latest_turn.question
            == "Rafah"
        )

    asyncio.run(scenario())


# --------------------------------------------------
# Tool and validation metadata
# --------------------------------------------------


def test_successful_tool_names(service):
    result = make_result(
        tool_calls=(
            ToolCall(
                name="resolve_location",
                arguments={"name": "Jabalia"},
            ),
            ToolCall(
                name="get_debris_by_area",
                arguments={
                    "area_type": "locality",
                    "area_code": "24552790",
                },
            ),
        ),
        tool_results=(
            ToolResult(
                name="resolve_location",
                result={"status": "resolved"},
            ),
            ToolResult(
                name="get_debris_by_area",
                result={"debris_tonnes": 6137699},
            ),
        ),
    )

    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(
            return_value=SafeAssistantResult(
                success=True,
                result=result,
            )
        ),
    ):
        response = ask(service)

    assert response.success

    assert response.tools_used == [
        "resolve_location",
        "get_debris_by_area",
    ]


def test_duplicate_tools_are_removed(service):
    call = ToolCall(
        name="resolve_location",
        arguments={"name": "Jabalia"},
    )

    tool_result = ToolResult(
        name="resolve_location",
        result={"status": "resolved"},
    )

    result = make_result(
        tool_calls=(call, call),
        tool_results=(tool_result, tool_result),
    )

    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(
            return_value=SafeAssistantResult(
                success=True,
                result=result,
            )
        ),
    ):
        response = ask(service)

    assert response.tools_used == [
        "resolve_location"
    ]


def test_failed_tools_are_excluded(service):
    result = make_result(
        tool_calls=(
            ToolCall(
                name="resolve_location",
                arguments={"name": "Jabalia"},
            ),
            ToolCall(
                name="get_debris_by_area",
                arguments={},
            ),
        ),
        tool_results=(
            ToolResult(
                name="resolve_location",
                result={"status": "resolved"},
            ),
            ToolResult(
                name="get_debris_by_area",
                result={"error": "Tool failed"},
                is_error=True,
            ),
        ),
    )

    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(
            return_value=SafeAssistantResult(
                success=True,
                result=result,
            )
        ),
    ):
        response = ask(service)

    assert response.success

    assert response.tools_used == [
        "resolve_location"
    ]


def test_clarification_metadata(service):
    result = make_result(
        answer="Which Gaza area do you mean?",
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=False,
            requires_clarification=True,
            warnings=(
                "Geographic clarification is required.",
            ),
        ),
    )

    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(
            return_value=SafeAssistantResult(
                success=True,
                result=result,
            )
        ),
    ):
        response = ask(service)

    assert response.success
    assert response.validation.requires_clarification

    assert response.validation.warnings == [
        "Geographic clarification is required."
    ]


def test_evidence_metadata(service):
    result = make_result(
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        )
    )

    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(
            return_value=SafeAssistantResult(
                success=True,
                result=result,
            )
        ),
    ):
        response = ask(service)

    assert response.validation.has_evidence


# --------------------------------------------------
# Invalid requests and sessions
# --------------------------------------------------


@pytest.mark.parametrize(
    "invalid_request",
    [None, {}, [], "Hello", 123, True],
)
def test_invalid_request_type(service, invalid_request):
    response = asyncio.run(
        service.ask(invalid_request)
    )

    assert_error(
        response,
        "invalid_question",
        False,
    )

    assert service.session_manager.session_count == 0

def test_unknown_session(service):
    response = ask(
        service,
        session_id="unknown-session",
    )

    assert_error(
        response,
        "invalid_session",
        False,
    )

    assert response.session_id == "unknown-session"
    assert service.session_manager.session_count == 0


def test_invalid_session_localization(service):
    english = ask(
        service,
        "Hello",
        "unknown-session",
    )

    arabic = ask(
        service,
        "مرحبا",
        "unknown-session",
    )

    assert english.error.code == "invalid_session"
    assert arabic.error.code == "invalid_session"

    assert english.error.message != arabic.error.message


def test_session_capacity(service):
    async def scenario():
        for _ in range(3):
            response = await service.ask(
                AssistantRequest(question="Hello")
            )

            assert response.success

        response = await service.ask(
            AssistantRequest(question="New session")
        )

        assert_error(
            response,
            "session_limit",
            True,
        )

        assert (
            service.session_manager.session_count
            == 3
        )

    asyncio.run(scenario())


def test_existing_session_works_at_capacity(service):
    async def scenario():
        first = await service.ask(
            AssistantRequest(question="First")
        )

        for _ in range(2):
            await service.ask(
                AssistantRequest(question="Hello")
            )

        followup = await service.ask(
            AssistantRequest(
                question="Follow-up",
                session_id=first.session_id,
            )
        )

        assert followup.success
        assert followup.session_id == first.session_id

    asyncio.run(scenario())


# --------------------------------------------------
# Structured execution errors
# --------------------------------------------------


@pytest.mark.parametrize(
    "exception,code,retryable",
    [
        (TimeoutError(), "timeout", True),
        (
            ConnectionError(),
            "service_unavailable",
            True,
        ),
        (
            RuntimeError("Sensitive details"),
            "internal_error",
            False,
        ),
    ],
)
def test_execution_exceptions(
    service,
    exception,
    code,
    retryable,
):
    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(side_effect=exception),
    ):
        response = ask(service)

    assert_error(response, code, retryable)
    assert response.session_id


@pytest.mark.parametrize(
    "code,retryable",
    [
        ("invalid_question", False),
        ("rate_limit", True),
        ("timeout", True),
        ("service_unavailable", True),
        ("processing_limit", False),
        ("configuration_error", False),
        ("internal_error", False),
    ],
)
def test_safe_execution_error_mapping(
    service,
    code,
    retryable,
):
    outcome = SafeAssistantResult(
        success=False,
        error=AssistantError(
            code=code,
            message="Example error.",
            retryable=retryable,
        ),
    )

    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(return_value=outcome),
    ):
        response = ask(service)

    assert_error(response, code, retryable)

    assert response.error.message == "Example error."


def test_execution_error_is_sanitized(service):
    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(
            side_effect=RuntimeError(
                "SECRET_INTERNAL_VALUE"
            )
        ),
    ):
        response = ask(service)

    assert "SECRET_INTERNAL_VALUE" not in (
        response.model_dump_json()
    )


def test_failed_request_retains_session(service):
    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(
            side_effect=TimeoutError()
        ),
    ):
        response = ask(service)

    assert not response.success
    assert response.session_id

    session = service.session_manager.get_session(
        response.session_id
    )

    assert session.context.turn_count == 0


# --------------------------------------------------
# Malformed internal results
# --------------------------------------------------


@pytest.mark.parametrize(
    "outcome",
    [
        SafeAssistantResult(
            success=True,
            result=None,
        ),
        SafeAssistantResult(
            success=False,
            error=None,
        ),
        SafeAssistantResult(
            success=True,
            result=make_result(validation=None),
        ),
        SafeAssistantResult(
            success=True,
            result=make_result(answer=""),
        ),
        SafeAssistantResult(
            success=True,
            result=make_result(model=""),
        ),
        SafeAssistantResult(
            success=True,
            result=make_result(provider=""),
        ),
        SafeAssistantResult(
            success=True,
            result=make_result(rounds=0),
        ),
        SafeAssistantResult(
            success=True,
            result=make_result(
                validation=ResponseValidation(
                    is_valid=False,
                    has_evidence=False,
                    requires_clarification=False,
                )
            ),
        ),
        SafeAssistantResult(
            success=True,
            result=make_result(
                tool_calls=(
                    ToolCall(
                        name="resolve_location",
                        arguments={},
                    ),
                ),
                tool_results=(),
            ),
        ),
    ],
)
def test_malformed_internal_result(service, outcome):
    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(return_value=outcome),
    ):
        response = ask(service)

    assert_error(
        response,
        "internal_error",
        False,
    )


# --------------------------------------------------
# Session lifecycle
# --------------------------------------------------


def test_reset_session(service):
    async def scenario():
        response = await service.ask(
            AssistantRequest(question="Hello")
        )

        await service.reset_session(
            response.session_id
        )

        session = service.session_manager.get_session(
            response.session_id
        )

        assert session.context.turn_count == 0

    asyncio.run(scenario())


def test_reset_unknown_session(service):
    with pytest.raises(SessionNotFoundError):
        asyncio.run(
            service.reset_session("unknown-session")
        )


def test_delete_session(service):
    async def scenario():
        first = await service.ask(
            AssistantRequest(question="Hello")
        )

        await service.delete_session(
            first.session_id
        )

        assert (
            service.session_manager.session_count
            == 0
        )

        response = await service.ask(
            AssistantRequest(
                question="Hello again",
                session_id=first.session_id,
            )
        )

        assert_error(
            response,
            "invalid_session",
            False,
        )

    asyncio.run(scenario())


def test_delete_unknown_session(service):
    with pytest.raises(SessionNotFoundError):
        asyncio.run(
            service.delete_session("unknown-session")
        )


# --------------------------------------------------
# Public serialization
# --------------------------------------------------


def test_public_response_serialization(service):
    response = ask(service)

    payload = response.model_dump(mode="json")

    assert payload["success"] is True
    assert payload["session_id"]
    assert payload["error"] is None
    assert payload["validation"]["is_valid"] is True


def test_public_response_json_roundtrip(service):
    response = ask(service)

    restored = AssistantResponse.model_validate_json(
        response.model_dump_json()
    )

    assert restored == response


def test_public_response_excludes_internal_data(service):
    payload = ask(service).model_dump(mode="json")

    assert "tool_results" not in payload
    assert "tool_calls" not in payload
    assert "context" not in payload
    assert "api_key" not in payload
    assert "system_instruction" not in payload

# --------------------------------------------------
# Spatial visualization integration — LLM-005
# --------------------------------------------------


@pytest.fixture
def mock_spatial_metadata():
    return {
        "analysis_type": "debris_by_area",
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
            },
            {
                "label": "Unknown debris",
                "value": None,
                "unit": "tonnes",
            },
        ],
        "feature_refs": [
            {
                "layer_name": "unep_debris_gaza",
                "id_field": "source_fid",
                "feature_ids": ["1", "2"],
            }
        ],
        "limitations": ["Synthetic example."],
    }


def test_service_preserves_spatial_metadata(
    service,
    mock_spatial_metadata,
):
    result = make_result(
        tool_calls=(
            ToolCall(
                name="get_debris_by_area",
                arguments={},
            ),
        ),
        tool_results=(
            ToolResult(
                name="get_debris_by_area",
                result={
                    "results": [{"locality_code": "MOCK_001", "debris_tonnes": 5000}],
                    "spatial_metadata": mock_spatial_metadata
                },
            ),
        ),
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    )

    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(
            return_value=SafeAssistantResult(
                success=True,
                result=result,
            )
        ),
    ):
        response = ask(service)

    assert response.success
    assert response.answer == result.answer
    assert response.visualization is not None

    visualization = response.visualization

    assert visualization.areas[0].area_code == "MOCK_001"
    assert visualization.metrics[0].value == 5000
    assert visualization.metrics[1].value is None
    assert visualization.layers[0].feature_ids == ["1", "2"]
    assert visualization.limitations == ["Synthetic example."]


def test_service_conversation_has_no_visualization(service):
    response = ask(service, "Hello")

    assert response.success
    assert response.visualization is None


@pytest.mark.parametrize(
    "payload,is_error",
    [
        ({}, False),
        ({"spatial_metadata": None}, False),
        ({"spatial_metadata": {}}, False),
        ({"spatial_metadata": "invalid"}, False),
        (
            {
                "spatial_metadata": {
                    "analysis_type": "debris"
                }
            },
            False,
        ),
        (
            {
                "spatial_metadata": {
                    "analysis_type": "debris",
                    "metrics": [
                        {
                            "label": "Debris",
                            "value": 5000,
                            "unit": "tonnes",
                        }
                    ],
                }
            },
            True,
        ),
    ],
)
def test_service_ignores_unusable_spatial_metadata(
    payload,
    is_error,
):
    result = make_result(
        tool_results=(
            ToolResult(
                name="get_debris_by_area",
                result=payload,
                is_error=is_error,
            ),
        ),
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    )

    assert AssistantService._build_visualization(result) is None


@pytest.mark.parametrize(
    "is_valid,has_evidence,requires_clarification",
    [
        (False, True, False),
        (True, False, False),
        (True, True, True),
    ],
)
def test_service_blocks_unvalidated_visualization(
    mock_spatial_metadata,
    is_valid,
    has_evidence,
    requires_clarification,
):
    result = make_result(
        tool_results=(
            ToolResult(
                name="get_debris_by_area",
                result={
                    "spatial_metadata": mock_spatial_metadata
                },
            ),
        ),
        validation=ResponseValidation(
            is_valid=is_valid,
            has_evidence=has_evidence,
            requires_clarification=requires_clarification,
        ),
    )

    assert AssistantService._build_visualization(result) is None


def test_service_deduplicates_spatial_references(
    mock_spatial_metadata,
):
    tool_result = ToolResult(
        name="get_debris_by_area",
        result={
            "results": [{"locality_code": "MOCK_001", "debris_tonnes": 5000}],
            "spatial_metadata": mock_spatial_metadata
        },
    )

    result = make_result(
        tool_results=(tool_result, tool_result),
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    )

    visualization = AssistantService._build_visualization(
        result
    )

    assert visualization is not None
    assert len(visualization.areas) == 1
    assert len(visualization.layers) == 1
    assert len(visualization.limitations) == 1
    assert len(visualization.metrics) == 4


# --------------------------------------------------
# Visualization grounding — LLM-009
# --------------------------------------------------


@pytest.mark.parametrize(
    "payload,is_error",
    [
        ({"error": "Analysis failed"}, True),
        ({"status": "unavailable"}, False),
        ({"status": "failed"}, False),
        ({"error": "Data unavailable"}, False),
    ],
)
def test_grounding_blocks_failed_analysis_visualization(
    mock_spatial_metadata,
    payload,
    is_error,
):
    result = make_result(
        tool_results=(
            ToolResult(
                name="get_debris_by_area",
                result={
                    **payload,
                    "spatial_metadata": mock_spatial_metadata,
                },
                is_error=is_error,
            ),
        ),
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    )

    assert AssistantService._build_visualization(
        result
    ) is None


def test_grounding_blocks_health_check_visualization(
    mock_spatial_metadata,
):
    result = make_result(
        tool_results=(
            ToolResult(
                name="health_check",
                result={
                    "status": "ok",
                    "spatial_metadata": mock_spatial_metadata,
                },
            ),
        ),
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    )

    assert AssistantService._build_visualization(
        result
    ) is None


def test_grounding_blocks_map_when_analysis_unavailable(
    mock_spatial_metadata,
):
    result = make_result(
        tool_results=(
            ToolResult(
                name="resolve_location",
                result={
                    "status": "resolved",
                    "spatial_metadata": mock_spatial_metadata,
                },
            ),
            ToolResult(
                name="get_debris_by_area",
                result={"debris_tonnes": None},
            ),
        ),
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    )

    assert AssistantService._build_visualization(
        result
    ) is None


def test_grounding_preserves_zero_value_visualization(
    mock_spatial_metadata,
):
    mock_spatial_metadata["metrics"][0]["value"] = 0

    result = make_result(
        tool_results=(
            ToolResult(
                name="get_debris_by_area",
                result={
                    "debris_tonnes": 0,
                    "spatial_metadata": mock_spatial_metadata,
                },
            ),
        ),
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    )

    visualization = AssistantService._build_visualization(
        result
    )

    assert visualization is not None
    assert visualization.metrics[0].value == 0
    assert visualization.metrics[1].value is None

def test_service_returns_multiple_analyses(
    service,
    mock_spatial_metadata,
):
    result = make_result(
        analyses=(
            AnalysisResult(
                analysis_id="analysis-1",
                tool_name="get_debris_by_area",
                arguments={
                    "area_type": "locality",
                    "area_code": "MOCK_001",
                },
                status="available",
                result={
                    "spatial_metadata": mock_spatial_metadata,
                    "internal_data": "PRIVATE_TEST_VALUE",
                },
                area=AnalysisArea(
                    area_type="locality",
                    area_code="MOCK_001",
                ),
            ),
            AnalysisResult(
                analysis_id="analysis-2",
                tool_name="get_building_damage",
                arguments={},
                status="failed",
            ),
        ),
        analysis_coverage=AnalysisCoverage(
            status="partial",
            covered_requirements=("debris",),
            missing_requirements=("buildings",),
        ),
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    )

    with patch(
        f"{MODULE}.safe_ask",
        new=AsyncMock(
            return_value=SafeAssistantResult(
                success=True,
                result=result,
            )
        ),
    ):
        response = ask(service)

    assert response.success
    assert len(response.analyses) == 2

    first, second = response.analyses

    assert first.analysis_id == "analysis-1"
    assert first.status == "available"
    assert len(first.areas) == 1
    assert first.areas[0].area_code == "MOCK_001"
    assert first.metrics[0].value == 5000
    assert first.metrics[1].value is None
    assert first.layers[0].feature_ids == ["1", "2"]
    assert first.limitations == ["Synthetic example."]

    assert second.analysis_id == "analysis-2"
    assert second.status == "failed"
    assert second.metrics == []
    assert second.layers == []

    assert response.analysis_coverage.status == "partial"
    assert response.analysis_coverage.covered_requirements == [
        "debris"
    ]
    assert response.analysis_coverage.missing_requirements == [
        "buildings"
    ]

    assert "PRIVATE_TEST_VALUE" not in response.model_dump_json()

def test_service_ordinary_chat_has_no_analysis_metadata(
    service,
):
    response = ask(service, "Hello")

    assert response.success
    assert response.analyses == []
    assert response.analysis_coverage is None

def test_service_preserves_unavailable_analysis():
    result = make_result(
        analyses=(
            AnalysisResult(
                analysis_id="analysis-1",
                tool_name="get_debris_statistics",
                arguments={},
                status="unavailable",
            ),
        ),
        analysis_coverage=AnalysisCoverage(
            status="unavailable",
            covered_requirements=(),
            missing_requirements=("debris",),
        ),
    )

    analyses = AssistantService._build_analyses(result)
    coverage = AssistantService._build_analysis_coverage(result)

    assert len(analyses) == 1
    assert analyses[0].status == "unavailable"
    assert analyses[0].metrics == []
    assert analyses[0].records == []
    assert analyses[0].layers == []

    assert coverage.status == "unavailable"
    assert coverage.missing_requirements == ["debris"]


def test_service_preserves_scalar_analysis_records():
    result = make_result(
        analyses=(
            AnalysisResult(
                analysis_id="analysis-1",
                tool_name="get_building_damage",
                arguments={},
                status="available",
                result={
                    "results": [
                        {
                            "damage_label": "Destroyed",
                            "building_count": 0,
                            "internal": {"not": "exposed"},
                        },
                        {
                            "damage_label": "Severe damage",
                            "building_count": 3,
                        },
                    ],
                },
            ),
            AnalysisResult(
                analysis_id="analysis-2",
                tool_name="get_building_damage",
                arguments={},
                status="failed",
            ),
        ),
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    )

    available, failed = AssistantService._build_analyses(result)

    assert available.records == [
        {"damage_label": "Destroyed", "building_count": 0},
        {"damage_label": "Severe damage", "building_count": 3},
    ]
    assert failed.records == []

@pytest.mark.parametrize(
    "is_valid,requires_clarification",
    [
        (False, False),
        (True, True),
    ],
)
def test_service_blocks_unvalidated_analyses(
    is_valid,
    requires_clarification,
):
    result = make_result(
        analyses=(
            AnalysisResult(
                analysis_id="analysis-1",
                tool_name="get_debris_statistics",
                arguments={},
                status="available",
                result={"total_known_debris_tonnes": 5000},
            ),
        ),
        analysis_coverage=AnalysisCoverage(
            status="complete",
            covered_requirements=("debris",),
            missing_requirements=(),
        ),
        validation=ResponseValidation(
            is_valid=is_valid,
            has_evidence=True,
            requires_clarification=requires_clarification,
        ),
    )

    assert AssistantService._build_analyses(result) == []
    assert (
        AssistantService._build_analysis_coverage(result)
        is None
    )

@pytest.mark.parametrize(
    "metadata",
    [
        None,
        {},
        "invalid",
    ],
)
def test_service_analysis_ignores_invalid_metadata(metadata):
    result = make_result(
        analyses=(
            AnalysisResult(
                analysis_id="analysis-1",
                tool_name="get_debris_statistics",
                arguments={},
                status="available",
                result={
                    "total_known_debris_tonnes": 5000,
                    "spatial_metadata": metadata,
                },
            ),
        ),
        validation=ResponseValidation(
            is_valid=True,
            has_evidence=True,
            requires_clarification=False,
        ),
    )

    analyses = AssistantService._build_analyses(result)

    assert len(analyses) == 1
    assert analyses[0].status == "available"
    assert analyses[0].metrics == []
    assert analyses[0].layers == []
