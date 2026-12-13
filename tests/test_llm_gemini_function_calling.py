
"""Tests for native Gemini function calling."""

from unittest.mock import MagicMock, patch

import pytest
from google.genai import types

from rubbleloop.llm.config import LLMConfig
from rubbleloop.llm.gemini_provider import GeminiProvider
from rubbleloop.llm.provider import (
    LLMToolResponse,
    ToolDefinition,
)


@pytest.fixture
def provider():
    with patch(
        "rubbleloop.llm.gemini_provider.genai.Client"
    ):
        instance = GeminiProvider(
            LLMConfig(api_key="test-api-key")
        )

        yield instance


@pytest.fixture
def contents():
    return [
        types.Content(
            role="user",
            parts=[
                types.Part.from_text(
                    text="How much debris is in Jabalia?"
                )
            ],
        )
    ]


@pytest.fixture
def tools():
    return [
        ToolDefinition(
            name="resolve_location",
            description="Resolve a geographic location.",
            input_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                },
                "required": ["name"],
            },
        )
    ]


def mock_response(provider, parts):
    content = types.Content(
        role="model",
        parts=parts,
    )

    response = MagicMock()
    response.candidates = [
        types.Candidate(content=content)
    ]

    provider.client.models.generate_content.return_value = (
        response
    )

    return response.candidates[0].content


def make_function_part(
    name="resolve_location",
    arguments=None,
    call_id=None,
):
    return types.Part(
        function_call=types.FunctionCall(
            name=name,
            args=arguments,
            id=call_id,
        )
    )


def test_text_only_response(provider, contents, tools):
    mock_response(
        provider,
        [types.Part.from_text(text="Example answer.")],
    )

    result, raw_content = provider.generate_with_tools(
        contents,
        tools,
    )

    assert isinstance(result, LLMToolResponse)
    assert result.text == "Example answer."
    assert result.tool_calls == ()
    assert not result.requires_tool_execution
    assert result.provider == "gemini"


def test_single_function_call(provider, contents, tools):
    mock_response(
        provider,
        [
            make_function_part(
                arguments={"name": "Jabalia"},
            )
        ],
    )

    result, _ = provider.generate_with_tools(
        contents,
        tools,
    )

    assert result.requires_tool_execution
    assert len(result.tool_calls) == 1

    call = result.tool_calls[0]

    assert call.name == "resolve_location"
    assert call.arguments == {"name": "Jabalia"}


def test_arabic_function_arguments(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [
            make_function_part(
                arguments={"name": "جباليا"},
            )
        ],
    )

    result, _ = provider.generate_with_tools(
        contents,
        tools,
    )

    assert result.tool_calls[0].arguments == {
        "name": "جباليا"
    }


def test_multiple_function_calls(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [
            make_function_part(
                arguments={"name": "Jabalia"},
            ),
            make_function_part(
                arguments={"name": "Rafah"},
            ),
        ],
    )

    result, _ = provider.generate_with_tools(
        contents,
        tools,
    )

    assert len(result.tool_calls) == 2

    assert result.tool_calls[0].arguments == {
        "name": "Jabalia"
    }

    assert result.tool_calls[1].arguments == {
        "name": "Rafah"
    }


def test_function_call_id_preserved(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [
            make_function_part(
                arguments={"name": "Gaza"},
                call_id="call-123",
            )
        ],
    )

    result, _ = provider.generate_with_tools(
        contents,
        tools,
    )

    assert result.tool_calls[0].call_id == "call-123"


def test_function_call_without_arguments(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [
            make_function_part(
                name="get_debris_statistics",
            )
        ],
    )

    result, _ = provider.generate_with_tools(
        contents,
        tools,
    )

    assert result.tool_calls[0].arguments == {}


def test_mixed_text_and_function_call(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [
            types.Part.from_text(
                text="Checking the location."
            ),
            make_function_part(
                arguments={"name": "Jabalia"},
            ),
        ],
    )

    result, _ = provider.generate_with_tools(
        contents,
        tools,
    )

    assert result.text == "Checking the location."
    assert result.requires_tool_execution


def test_thought_text_excluded(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [
            types.Part(
                text="Internal reasoning.",
                thought=True,
            ),
            types.Part.from_text(
                text="Final answer."
            ),
        ],
    )

    result, _ = provider.generate_with_tools(
        contents,
        tools,
    )

    assert result.text == "Final answer."
    assert "Internal reasoning" not in result.text


def test_original_content_preserved(
    provider,
    contents,
    tools,
):
    original = mock_response(
        provider,
        [
            types.Part(
                function_call=types.FunctionCall(
                    name="resolve_location",
                    args={"name": "Gaza"},
                ),
                thought_signature=b"test-signature",
            )
        ],
    )

    _, raw_content = provider.generate_with_tools(
        contents,
        tools,
    )

    assert raw_content is original

    assert (
        raw_content.parts[0].thought_signature
        == b"test-signature"
    )


def test_automatic_function_calling_disabled(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [types.Part.from_text(text="Answer.")],
    )

    provider.generate_with_tools(
        contents,
        tools,
    )

    request = (
        provider.client.models.generate_content
        .call_args.kwargs
    )

    config = request["config"]

    assert config.automatic_function_calling.disable is True


def test_tools_sent_to_gemini(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [types.Part.from_text(text="Answer.")],
    )

    provider.generate_with_tools(
        contents,
        tools,
    )

    request = (
        provider.client.models.generate_content
        .call_args.kwargs
    )

    declarations = (
        request["config"]
        .tools[0]
        .function_declarations
    )

    assert declarations[0].name == "resolve_location"


def test_system_instruction_forwarded(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [types.Part.from_text(text="Answer.")],
    )

    provider.generate_with_tools(
        contents,
        tools,
        system_instruction="Use MCP tools.",
    )

    request = (
        provider.client.models.generate_content
        .call_args.kwargs
    )

    assert (
        request["config"].system_instruction
        == "Use MCP tools."
    )


def test_empty_contents_rejected(provider, tools):
    with pytest.raises(ValueError):
        provider.generate_with_tools([], tools)

    provider.client.models.generate_content.assert_not_called()


def test_missing_candidates(
    provider,
    contents,
    tools,
):
    response = MagicMock()
    response.candidates = []

    provider.client.models.generate_content.return_value = (
        response
    )

    with pytest.raises((ValueError, RuntimeError)):
        provider.generate_with_tools(contents, tools)


def test_missing_candidate_content(
    provider,
    contents,
    tools,
):
    response = MagicMock()
    response.candidates = [
        types.Candidate(content=None)
    ]

    provider.client.models.generate_content.return_value = (
        response
    )

    with pytest.raises((ValueError, RuntimeError)):
        provider.generate_with_tools(contents, tools)


def test_empty_response_parts(
    provider,
    contents,
    tools,
):
    mock_response(provider, [])

    with pytest.raises((ValueError, RuntimeError)):
        provider.generate_with_tools(contents, tools)


def test_missing_function_name(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [
            make_function_part(
                name=None,
                arguments={"name": "Gaza"},
            )
        ],
    )

    with pytest.raises((ValueError, RuntimeError)):
        provider.generate_with_tools(contents, tools)


def test_whitespace_only_response(
    provider,
    contents,
    tools,
):
    mock_response(
        provider,
        [types.Part.from_text(text="   ")],
    )

    with pytest.raises((ValueError, RuntimeError)):
        provider.generate_with_tools(contents, tools)


def test_provider_exception_propagates(
    provider,
    contents,
    tools,
):
    provider.client.models.generate_content.side_effect = (
        RuntimeError("Provider unavailable.")
    )

    with pytest.raises(
        RuntimeError,
        match="Provider unavailable",
    ):
        provider.generate_with_tools(contents, tools)
