
"""Deterministic grounding safeguards for assistant answers."""

from rubbleloop.llm.error_handling import detect_language
from rubbleloop.llm.provider import ToolResult
from rubbleloop.llm.response_validation import (
    NON_ANALYTICAL_TOOLS,
    is_analytical_evidence,
)


def has_unavailable_analysis(
    tool_results: tuple[ToolResult, ...],
) -> bool:
    """Check whether all attempted analyses lack usable evidence."""

    analytical_attempts = [
        result
        for result in tool_results
        if result.name not in NON_ANALYTICAL_TOOLS
    ]

    return bool(analytical_attempts) and not any(
        is_analytical_evidence(result)
        for result in analytical_attempts
    )


def apply_grounding_fallback(
    question: str,
    answer: str,
    tool_results: tuple[ToolResult, ...] = (),
) -> str:
    """Replace unsupported answers when analysis is unavailable."""

    if not has_unavailable_analysis(tool_results):
        return answer

    if detect_language(question) == "ar":
        return (
            "تعذر الحصول على نتائج التحليل المطلوبة "
            "من البيانات المتاحة. "
            "لا يمكن تقديم إحصائيات أو نتائج مكانية "
            "موثوقة لهذا الطلب."
        )

    return (
        "The requested analysis results could not be "
        "obtained from the available data. "
        "Reliable statistics or spatial results "
        "cannot be provided for this request."
    )
