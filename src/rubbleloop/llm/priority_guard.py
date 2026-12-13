
"""Enforce priority tool selection for explicit geographic units."""

import re

from rubbleloop.llm.provider import ToolCall
from rubbleloop.llm.tool_validation import ToolValidationError

LOCALITY_PATTERN = re.compile(
    r"\b(localities|locality|cities|city|towns|town|"
    r"population centers|population centres|"
    r"و?التجمعات السكانية|و?التجمع السكاني|"
    r"و?المدن|و?البلدات)\b",
    re.IGNORECASE,
)

RESIDENTIAL_PATTERN = re.compile(
    r"\b(residential areas?|residential polygons?|"
    r"و?المناطق السكنية|و?المنطقة السكنية)\b",
    re.IGNORECASE,
)

PRIORITY_TOOLS = frozenset({
    "get_priority_ranking",
    "get_locality_priority_comparison",
})


def enforce_priority_scope(
    question: str,
    call: ToolCall,
) -> None:
    """Reject priority tools that conflict with explicit scope."""

    if call.name not in PRIORITY_TOOLS:
        return

    locality_requested = bool(
        LOCALITY_PATTERN.search(question)
    )

    residential_requested = bool(
        RESIDENTIAL_PATTERN.search(question)
    )

    if locality_requested and not residential_requested:
        if call.name != "get_locality_priority_comparison":
            raise ToolValidationError(
                "The question explicitly requests localities. "
                "Use get_locality_priority_comparison instead."
            )

    if residential_requested and not locality_requested:
        if call.name != "get_priority_ranking":
            raise ToolValidationError(
                "The question explicitly requests residential "
                "areas. Use get_priority_ranking instead."
            )
