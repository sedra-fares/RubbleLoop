
"""Safe, user-facing assistant error messages."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class AssistantError:
    code: str
    message: str
    retryable: bool


ERROR_MESSAGES = {
    "invalid_question": (
        "Please enter a valid question.",
        "يرجى إدخال سؤال صالح.",
        False,
    ),
    "rate_limit": (
        "The assistant is temporarily busy. Please try again later.",
        "المساعد مشغول مؤقتاً. يرجى المحاولة لاحقاً.",
        True,
    ),
    "timeout": (
        "The request took too long. Please try again.",
        "استغرق الطلب وقتاً طويلاً. يرجى المحاولة مرة أخرى.",
        True,
    ),
    "service_unavailable": (
        "The assistant service is temporarily unavailable.",
        "خدمة المساعد غير متاحة مؤقتاً.",
        True,
    ),
    "processing_limit": (
        "The question could not be completed within the processing "
        "limits. Please try a more specific question.",
        "تعذر إكمال السؤال ضمن حدود المعالجة. "
        "يرجى طرح سؤال أكثر تحديداً.",
        False,
    ),
    "configuration_error": (
        "The assistant service is not configured correctly.",
        "خدمة المساعد غير مهيأة بشكل صحيح.",
        False,
    ),
    "internal_error": (
        "The assistant could not complete your request.",
        "تعذر على المساعد إكمال طلبك.",
        False,
    ),
}


def detect_language(question: str) -> str:
    """Detect Arabic text, otherwise default to English."""

    if re.search(r"[\u0600-\u06FF]", question):
        return "ar"

    return "en"


def build_assistant_error(
    code: str,
    question: str = "",
) -> AssistantError:
    """Return a safe localized error without internal details."""

    if code not in ERROR_MESSAGES:
        code = "internal_error"

    english, arabic, retryable = ERROR_MESSAGES[code]

    return AssistantError(
        code=code,
        message=(
            arabic
            if detect_language(question) == "ar"
            else english
        ),
        retryable=retryable,
    )

def classify_exception(exc: Exception) -> str:
    """Map internal exceptions to safe assistant error codes."""

    if isinstance(exc, ExceptionGroup):
        codes = {classify_exception(child) for child in exc.exceptions}
        return codes.pop() if len(codes) == 1 else "internal_error"

    if isinstance(exc, TimeoutError):
        return "timeout"

    status_code = getattr(exc, "code", None)

    if status_code is None:
        status_code = getattr(exc, "status_code", None)

    if status_code == 429:
        return "rate_limit"

    if status_code in (401, 403):
        return "configuration_error"

    if status_code in (408, 504):
        return "timeout"

    if status_code in (500, 502, 503):
        return "service_unavailable"

    if isinstance(exc, ConnectionError):
        return "service_unavailable"

    return "internal_error"