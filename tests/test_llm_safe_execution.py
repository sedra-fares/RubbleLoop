
"""Tests for safe assistant execution."""

import asyncio

import pytest

from rubbleloop.llm.conversation import ConversationContext
from rubbleloop.llm.orchestrator import (
    AssistantResult,
    OrchestrationError,
)
from rubbleloop.llm.safe_execution import (
    SafeAssistantResult,
    safe_ask,
)


class FakeProviderError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__("Sensitive provider details")


class FakeAssistant:
    def __init__(self, error=None):
        self.error = error
        self.calls = []

    async def ask(self, question, *, context=None):
        self.calls.append((question, context))

        if self.error is not None:
            raise self.error

        return AssistantResult(
            question=question,
            answer="Test successful response.",
            model="test-model",
            provider="test-provider",
            tool_calls=(),
            tool_results=(),
            rounds=1,
        )


def execute(assistant, question, context=None):
    return asyncio.run(
        safe_ask(
            assistant,
            question,
            context=context,
        )
    )


def test_successful_request():
    assistant = FakeAssistant()

    outcome = execute(assistant, "Hello")

    assert isinstance(outcome, SafeAssistantResult)
    assert outcome.success is True
    assert outcome.error is None
    assert outcome.result is not None
    assert outcome.result.answer == "Test successful response."


def test_question_forwarded():
    assistant = FakeAssistant()

    execute(assistant, "How much debris?")

    assert assistant.calls == [
        ("How much debris?", None)
    ]


def test_context_forwarded():
    assistant = FakeAssistant()
    context = ConversationContext()

    execute(
        assistant,
        "How much debris?",
        context=context,
    )

    assert assistant.calls[0][1] is context


@pytest.mark.parametrize(
    "question",
    ["", "   ", "\n\t", None, 123, [], {}],
)
def test_invalid_question(question):
    assistant = FakeAssistant()

    outcome = execute(assistant, question)

    assert outcome.success is False
    assert outcome.result is None
    assert outcome.error.code == "invalid_question"
    assert outcome.error.retryable is False

    assert assistant.calls == []


@pytest.mark.parametrize(
    "status_code,expected,retryable",
    [
        (429, "rate_limit", True),
        (401, "configuration_error", False),
        (403, "configuration_error", False),
        (408, "timeout", True),
        (504, "timeout", True),
        (500, "service_unavailable", True),
        (502, "service_unavailable", True),
        (503, "service_unavailable", True),
        (400, "internal_error", False),
        (404, "internal_error", False),
    ],
)
def test_provider_errors(
    status_code,
    expected,
    retryable,
):
    assistant = FakeAssistant(
        error=FakeProviderError(status_code)
    )

    outcome = execute(assistant, "Hello")

    assert outcome.success is False
    assert outcome.result is None
    assert outcome.error.code == expected
    assert outcome.error.retryable is retryable
    assert "Sensitive" not in outcome.error.message


@pytest.mark.parametrize(
    "message",
    [
        "Maximum reasoning rounds exceeded.",
        "Maximum tool calls exceeded.",
    ],
)
def test_processing_limits(message):
    assistant = FakeAssistant(
        error=OrchestrationError(message)
    )

    outcome = execute(assistant, "Compare all areas.")

    assert outcome.success is False
    assert outcome.error.code == "processing_limit"
    assert outcome.error.retryable is False


def test_other_orchestration_error():
    assistant = FakeAssistant(
        error=OrchestrationError(
            "Assistant response validation failed."
        )
    )

    outcome = execute(assistant, "Hello")

    assert outcome.success is False
    assert outcome.error.code == "internal_error"


def test_timeout():
    assistant = FakeAssistant(error=TimeoutError())

    outcome = execute(assistant, "Hello")

    assert outcome.success is False
    assert outcome.error.code == "timeout"
    assert outcome.error.retryable is True


def test_connection_error():
    assistant = FakeAssistant(
        error=ConnectionError()
    )

    outcome = execute(assistant, "Hello")

    assert outcome.success is False
    assert outcome.error.code == "service_unavailable"
    assert outcome.error.retryable is True


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("Sensitive runtime details"),
        ValueError("Sensitive value details"),
        TypeError("Sensitive type details"),
        Exception("Sensitive unexpected details"),
    ],
)
def test_unexpected_errors(error):
    assistant = FakeAssistant(error=error)

    outcome = execute(assistant, "Hello")

    assert outcome.success is False
    assert outcome.result is None
    assert outcome.error.code == "internal_error"
    assert outcome.error.retryable is False
    assert str(error) not in outcome.error.message


def test_arabic_error_localization():
    assistant = FakeAssistant(error=TimeoutError())

    outcome = execute(
        assistant,
        "كم كمية الركام في جباليا؟",
    )

    assert outcome.success is False
    assert outcome.error.code == "timeout"
    assert outcome.error.message == (
        "استغرق الطلب وقتاً طويلاً. يرجى المحاولة مرة أخرى."
    )


def test_no_automatic_retry():
    assistant = FakeAssistant(
        error=FakeProviderError(429)
    )

    outcome = execute(assistant, "Hello")

    assert outcome.error.retryable is True
    assert len(assistant.calls) == 1


def test_cancellation_is_not_swallowed():
    assistant = FakeAssistant(
        error=asyncio.CancelledError()
    )

    with pytest.raises(asyncio.CancelledError):
        execute(assistant, "Hello")


def test_mcp_nested_reasoning_limit_is_processing_limit():
    error = ExceptionGroup("stdio", [ExceptionGroup("session", [
        OrchestrationError("Maximum reasoning rounds exceeded.")
    ])])
    outcome = asyncio.run(safe_ask(FakeAssistant(error), "How much debris?"))
    assert not outcome.success
    assert outcome.error.code == "processing_limit"
