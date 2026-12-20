
"""Tests for localized assistant error handling."""

import pytest

from rubbleloop.llm.error_handling import (
    AssistantError,
    build_assistant_error,
    classify_exception,
    detect_language,
)


class FakeProviderError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__("Sensitive provider details")


class FakeHTTPError(Exception):
    def __init__(self, status_code):
        self.status_code = status_code
        super().__init__("Sensitive HTTP details")


@pytest.mark.parametrize(
    "question,expected",
    [
        ("Hello", "en"),
        ("How much debris?", "en"),
        ("", "en"),
        ("مرحبا", "ar"),
        ("كم كمية الركام في جباليا؟", "ar"),
        ("Gaza غزة", "ar"),
        ("12345", "en"),
    ],
)
def test_language_detection(question, expected):
    assert detect_language(question) == expected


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
def test_error_codes_and_retryability(code, retryable):
    error = build_assistant_error(code, "Hello")

    assert isinstance(error, AssistantError)
    assert error.code == code
    assert error.retryable is retryable
    assert error.message.strip()


@pytest.mark.parametrize(
    "code",
    [
        "invalid_question",
        "rate_limit",
        "timeout",
        "service_unavailable",
        "processing_limit",
        "configuration_error",
        "internal_error",
    ],
)
def test_arabic_error_messages(code):
    arabic = build_assistant_error(code, "مرحبا")
    english = build_assistant_error(code, "Hello")

    assert arabic.code == english.code
    assert arabic.retryable == english.retryable
    assert arabic.message != english.message
    assert detect_language(arabic.message) == "ar"


def test_unknown_error_fallback():
    error = build_assistant_error(
        "unknown_error",
        "Hello",
    )

    assert error.code == "internal_error"
    assert error.retryable is False


def test_unknown_error_arabic_fallback():
    error = build_assistant_error(
        "unknown_error",
        "مرحبا",
    )

    assert error.code == "internal_error"
    assert detect_language(error.message) == "ar"


def test_default_language_is_english():
    error = build_assistant_error("timeout")

    assert detect_language(error.message) == "en"


@pytest.mark.parametrize(
    "code,expected",
    [
        (429, "rate_limit"),
        (401, "configuration_error"),
        (403, "configuration_error"),
        (408, "timeout"),
        (504, "timeout"),
        (500, "service_unavailable"),
        (502, "service_unavailable"),
        (503, "service_unavailable"),
        (400, "internal_error"),
        (404, "internal_error"),
        (None, "internal_error"),
    ],
)
def test_provider_exception_classification(code, expected):
    assert classify_exception(
        FakeProviderError(code)
    ) == expected


@pytest.mark.parametrize(
    "status_code,expected",
    [
        (429, "rate_limit"),
        (401, "configuration_error"),
        (403, "configuration_error"),
        (408, "timeout"),
        (504, "timeout"),
        (500, "service_unavailable"),
        (502, "service_unavailable"),
        (503, "service_unavailable"),
        (404, "internal_error"),
    ],
)
def test_http_exception_classification(
    status_code,
    expected,
):
    assert classify_exception(
        FakeHTTPError(status_code)
    ) == expected


def test_timeout_exception():
    assert classify_exception(
        TimeoutError()
    ) == "timeout"


def test_connection_exception():
    assert classify_exception(
        ConnectionError()
    ) == "service_unavailable"


@pytest.mark.parametrize(
    "exception",
    [
        RuntimeError("Internal details"),
        ValueError("Invalid internal value"),
        TypeError("Internal type mismatch"),
        Exception("Unexpected error"),
    ],
)
def test_unexpected_exception_fallback(exception):
    assert classify_exception(
        exception
    ) == "internal_error"


def test_sensitive_exception_details_not_exposed():
    exception = FakeProviderError(429)

    code = classify_exception(exception)
    error = build_assistant_error(code, "Hello")

    assert str(exception) not in error.message
    assert "Sensitive" not in error.message


def test_sensitive_unknown_error_code_not_exposed():
    error = build_assistant_error(
        "secret-api-key-example",
        "Hello",
    )

    assert error.code == "internal_error"
    assert "secret-api-key-example" not in error.message


def test_nested_mcp_task_group_preserves_provider_rate_limit():
    from rubbleloop.llm.error_handling import classify_exception
    error = RuntimeError("Provider quota")
    error.code = 429
    wrapped = ExceptionGroup("stdio", [ExceptionGroup("session", [error])])
    assert classify_exception(wrapped) == "rate_limit"
