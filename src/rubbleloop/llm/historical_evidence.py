
"""Prepare verified historical MCP evidence for the LLM."""

from copy import deepcopy
from typing import Any

from rubbleloop.llm.conversation import ConversationContext
from rubbleloop.llm.result_reduction import reduce_tool_result


def build_historical_evidence(
    context: ConversationContext | None,
    max_turns: int = 5,
) -> list[dict[str, Any]]:
    """Collect successful MCP results from previous turns."""

    if type(max_turns) is not int or max_turns < 1:
        raise ValueError(
            "max_turns must be a positive integer."
        )

    if context is None:
        return []

    evidence = []

    for turn in context.turns[-max_turns:]:
        turn_evidence = []

        for call, result in zip(
            turn.tool_calls,
            turn.tool_results,
            strict=True,
        ):
            if result.is_error:
                continue

            if call.name != result.name:
                continue

            if result.name == "resolve_location":
                if result.result.get("status") != "resolved":
                    continue

            reduced = reduce_tool_result(result)

            turn_evidence.append({
                "tool_name": result.name,
                "arguments": deepcopy(call.arguments),
                "result": reduced.result,
            })

        if turn_evidence:
            evidence.append({
                "question": turn.question,
                "evidence_type": "historical_mcp_results",
                "tool_results": turn_evidence,
            })

    return evidence
