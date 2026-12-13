
"""Tests for the RubbleLoop Gemini LLM provider."""

from unittest.mock import MagicMock, patch

import pytest

from rubbleloop.llm.config import LLMConfig
from rubbleloop.llm.provider import LLMProvider, LLMResponse
from rubbleloop.llm.gemini_provider import GeminiProvider


@pytest.fixture
def mock_provider():
    """Create a Gemini provider without external API requests."""

    config = LLMConfig(
        api_key="test-api-key",
        model="gemini-3.1-flash-lite",
    )

    with patch(
        "rubbleloop.llm.gemini_provider.genai.Client"
    ) as mock_client_class:

        mock_client = mock_client_class.return_value
        provider = GeminiProvider(config)

        yield provider, mock_client, mock_client_class


def test_provider_interface(mock_provider):
    provider, _, _ = mock_provider

    assert isinstance(provider, LLMProvider)


def test_client_initialization(mock_provider):
    _, _, mock_client_class = mock_provider

    mock_client_class.assert_called_once_with(
        api_key="test-api-key",
    )


def test_generate_response(mock_provider):
    provider, client, _ = mock_provider

    client.models.generate_content.return_value = MagicMock(
        text="RubbleLoop test response."
    )

    response = provider.generate("Test question")

    assert isinstance(response, LLMResponse)
    assert response.text == "RubbleLoop test response."
    assert response.model == "gemini-3.1-flash-lite"
    assert response.provider == "gemini"


def test_generate_uses_configured_model(mock_provider):
    provider, client, _ = mock_provider

    client.models.generate_content.return_value = MagicMock(
        text="Test response"
    )

    provider.generate("Test question")

    arguments = client.models.generate_content.call_args.kwargs

    assert arguments["model"] == "gemini-3.1-flash-lite"
    assert arguments["contents"] == "Test question"


def test_system_instruction(mock_provider):
    provider, client, _ = mock_provider

    client.models.generate_content.return_value = MagicMock(
        text="Test response"
    )

    provider.generate(
        "Test question",
        system_instruction="You are RubbleLoop.",
    )

    arguments = client.models.generate_content.call_args.kwargs

    assert (
        arguments["config"].system_instruction
        == "You are RubbleLoop."
    )


def test_default_temperature(mock_provider):
    provider, client, _ = mock_provider

    client.models.generate_content.return_value = MagicMock(
        text="Test response"
    )

    provider.generate("Test question")

    arguments = client.models.generate_content.call_args.kwargs

    assert arguments["config"].temperature == pytest.approx(0.2)


@pytest.mark.parametrize(
    "prompt",
    ["", " ", "\n", None, 123, []],
)
def test_invalid_prompt(mock_provider, prompt):
    provider, client, _ = mock_provider

    with pytest.raises(ValueError, match="Prompt"):
        provider.generate(prompt)

    client.models.generate_content.assert_not_called()


@pytest.mark.parametrize(
    "response_text",
    [None, "", " ", "\n"],
)
def test_empty_model_response(mock_provider, response_text):
    provider, client, _ = mock_provider

    client.models.generate_content.return_value = MagicMock(
        text=response_text
    )

    with pytest.raises(RuntimeError, match="empty text response"):
        provider.generate("Test question")


def test_response_whitespace_removed(mock_provider):
    provider, client, _ = mock_provider

    client.models.generate_content.return_value = MagicMock(
        text="  Test response. \n"
    )

    response = provider.generate("Test question")

    assert response.text == "Test response."


def test_arabic_prompt_and_response(mock_provider):
    provider, client, _ = mock_provider

    question = "كم كمية الركام في جباليا؟"
    answer = "هذه إجابة تجريبية من نظام RubbleLoop."

    client.models.generate_content.return_value = MagicMock(
        text=answer
    )

    response = provider.generate(question)

    arguments = client.models.generate_content.call_args.kwargs

    assert arguments["contents"] == question
    assert response.text == answer


def test_api_error_propagation(mock_provider):
    provider, client, _ = mock_provider

    client.models.generate_content.side_effect = RuntimeError(
        "Simulated API failure"
    )

    with pytest.raises(RuntimeError, match="Simulated API failure"):
        provider.generate("Test question")


def test_response_is_immutable():
    response = LLMResponse(
        text="Test response",
        model="test-model",
        provider="gemini",
    )

    with pytest.raises(AttributeError):
        response.text = "Modified response"
