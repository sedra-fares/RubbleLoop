
"""Geographic resolution safeguards for LLM orchestration."""

import re

from rubbleloop.llm.provider import ToolCall, ToolResult


EXPLICIT_AREA_TYPE_PATTERNS = {
    "governorate": (
        r"\bgovernorate\b",
        r"محافظة",
        r"محافظه",
    ),
    "locality": (
        r"\blocality\b",
        r"\bcity\b",
        r"\btown\b",
        r"مدينة",
        r"مدينه",
        r"بلدة",
        r"بلده",
        r"تجمع",
    ),
    "neighborhood": (
        r"\bneighborhood\b",
        r"\bneighbourhood\b",
        r"(?<!\w)حي(?!\w)",
        r"(?<!\w)الحي(?!\w)",
    ),
}


def detect_explicit_area_types(
    question: str,
) -> set[str]:
    """Detect geographic levels explicitly mentioned by the user."""

    return {
        area_type
        for area_type, patterns
        in EXPLICIT_AREA_TYPE_PATTERNS.items()
        if any(
            re.search(
                pattern,
                question,
                flags=re.IGNORECASE,
            )
            for pattern in patterns
        )
    }


def enforce_resolution_scope(
    question: str,
    call: ToolCall,
) -> ToolCall:
    """Enforce explicitly requested geographic scope."""

    if call.name != "resolve_location":
        return call

    arguments = dict(call.arguments)

    explicit_types = detect_explicit_area_types(
        question
    )

    if len(explicit_types) == 1:
        # Apply the user's explicit geographic level,
        # even when Gemini omitted it.
        arguments["area_type"] = next(
            iter(explicit_types)
        )

    else:
        # Avoid assumptions when no level is specified
        # or multiple geographic levels are mentioned.
        arguments.pop("area_type", None)

    return ToolCall(
        name=call.name,
        arguments=arguments,
        call_id=call.call_id,
    )


def requires_geographic_clarification(
    result: ToolResult,
) -> bool:
    """Identify unresolved geographic requests."""

    if result.name != "resolve_location":
        return False

    if result.is_error:
        return True

    payload = result.result

    if not isinstance(payload, dict):
        return True

    status = payload.get("status")

    return status not in {"resolved", "not_found"}


def blocks_geographic_analysis(
    result: ToolResult,
) -> bool:
    """Prevent area-specific analysis without a resolved location."""

    if result.name != "resolve_location":
        return False

    if result.is_error or not isinstance(result.result, dict):
        return True

    return result.result.get("status") != "resolved"


def is_location_not_found(
    result: ToolResult,
) -> bool:
    """Identify a valid resolution attempt with no matching location."""

    return (
        result.name == "resolve_location"
        and not result.is_error
        and isinstance(result.result, dict)
        and result.result.get("status") == "not_found"
    )


def explicitly_strip_wide(question: str) -> bool:
    """Recognize explicit Gaza Strip scope in English or Arabic."""
    return bool(re.search(
        r"\b(?:Gaza-wide|across (?:the )?Gaza(?! (?:City|Governorate))|"
        r"in (?:the )?Gaza Strip)\b|(?:في|على مستوى) قطاع غزة", question, re.I
    ))
