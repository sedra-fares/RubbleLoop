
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
        # MCP/AnyIO wraps exceptions raised inside its asynchronous context.
        leaves = [exc]
        while any(isinstance(error, ExceptionGroup) for error in leaves):
            leaves = [child for error in leaves
                      for child in (error.exceptions if isinstance(error, ExceptionGroup) else [error])]
        if all(isinstance(error, OrchestrationError) and str(error) in (
            "Maximum reasoning rounds exceeded.", "Maximum tool calls exceeded."
        ) for error in leaves):
            code = "processing_limit"
        else:
            code = classify_exception(exc)
        return SafeAssistantResult(
            success=False,
            error=build_assistant_error(
                code,
                question,
            ),
        )
