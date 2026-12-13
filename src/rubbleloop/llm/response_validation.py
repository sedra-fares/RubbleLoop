
"""Validate assistant responses and supporting evidence."""

from dataclasses import dataclass
from typing import Any

from rubbleloop.llm.provider import ToolResult


@dataclass(frozen=True)
class ResponseValidation:
    is_valid: bool
    has_evidence: bool
    requires_clarification: bool
    warnings: tuple[str, ...] = ()


def is_usable_evidence(result: ToolResult) -> bool:
    """Check whether a tool result provides usable evidence."""

    if result.is_error:
        return False

    if not result.result:
        return False

    if result.name == "health_check":
        return False

    if result.name == "resolve_location":
        return result.result.get("status") == "resolved"

    return True


def validate_response(
    answer: str,
    tool_results: tuple[ToolResult, ...] = (),
    historical_evidence: list[dict[str, Any]] | None = None,
) -> ResponseValidation:
    """Check response structure and evidence availability."""

    warnings = []

    if not isinstance(answer, str) or not answer.strip():
        return ResponseValidation(
            is_valid=False,
            has_evidence=False,
            requires_clarification=False,
            warnings=("Assistant response is empty.",),
        )

    requires_clarification = any(
        result.name == "resolve_location"
        and (
            result.is_error
            or result.result.get("status") != "resolved"
        )
        for result in tool_results
    )

    current_evidence = any(
        is_usable_evidence(result)
        for result in tool_results
    )

    previous_evidence = any(
        is_usable_evidence(
            ToolResult(
                name=item["tool_name"],
                result=item["result"],
            )
        )
        for turn in (historical_evidence or [])
        for item in turn.get("tool_results", [])
    )

    has_evidence = current_evidence or previous_evidence

    if requires_clarification:
        warnings.append(
            "Geographic clarification is required."
        )

    if any(result.is_error for result in tool_results):
        warnings.append(
            "One or more tool executions failed."
        )

    if not has_evidence and not requires_clarification:
        warnings.append(
            "No supporting MCP evidence is available."
        )

    return ResponseValidation(
        is_valid=True,
        has_evidence=has_evidence,
        requires_clarification=requires_clarification,
        warnings=tuple(warnings),
    )
