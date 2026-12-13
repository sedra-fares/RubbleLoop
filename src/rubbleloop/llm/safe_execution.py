
"""Safe execution boundary for the RubbleLoop assistant."""

from dataclasses import dataclass

from rubbleloop.llm.conversation import ConversationContext
from rubbleloop.llm.error_handling import (
    AssistantError,
    build_assistant_error,
    classify_exception,
)
from rubbleloop.llm.orchestrator import (
    AssistantResult,
    OrchestrationError,
    RubbleLoopOrchestrator,
)


@dataclass(frozen=True)
class SafeAssistantResult:
    success: bool
    result: AssistantResult | None = None
    error: AssistantError | None = None


async def safe_ask(
    assistant: RubbleLoopOrchestrator,
    question: str,
    *,
    context: ConversationContext | None = None,
) -> SafeAssistantResult:
    """Execute an assistant request without exposing exceptions."""

    if not isinstance(question, str) or not question.strip():
        return SafeAssistantResult(
            success=False,
            error=build_assistant_error(
                "invalid_question",
                question if isinstance(question, str) else "",
            ),
        )

    try:
        result = await assistant.ask(
            question,
            context=context,
        )

        return SafeAssistantResult(
            success=True,
            result=result,
        )

    except OrchestrationError as exc:
        if str(exc) in (
            "Maximum reasoning rounds exceeded.",
            "Maximum tool calls exceeded.",
        ):
            code = "processing_limit"
        else:
            code = "internal_error"

        return SafeAssistantResult(
            success=False,
            error=build_assistant_error(code, question),
        )

    except Exception as exc:
        return SafeAssistantResult(
            success=False,
            error=build_assistant_error(
                classify_exception(exc),
                question,
            ),
        )
