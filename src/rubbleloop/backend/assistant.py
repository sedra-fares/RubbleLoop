
"""REST API integration for the RubbleLoop AI assistant."""

from functools import lru_cache

from fastapi import APIRouter, HTTPException, Response

from rubbleloop.llm import (
    AssistantRequest,
    AssistantResponse,
    AssistantService,
    SessionNotFoundError,
)


router = APIRouter(
    prefix="/assistant",
    tags=["AI Assistant"],
)


ERROR_STATUS_CODES = {
    "invalid_question": 422,
    "invalid_session": 404,
    "session_limit": 503,
    "rate_limit": 429,
    "timeout": 504,
    "service_unavailable": 503,
    "processing_limit": 422,
    "configuration_error": 503,
    "internal_error": 500,
}


@lru_cache(maxsize=1)
def get_assistant_service():
    """Reuse one assistant service per application process."""

    return AssistantService()


@router.get("/health")
async def assistant_health():
    """Report local assistant initialization status."""

    service = get_assistant_service()

    return {
        "status": (
            "ready" if service.is_ready else "unavailable"
        ),
        "ready": service.is_ready,
    }


@router.post(
    "/ask",
    response_model=AssistantResponse,
)
async def ask_assistant(
    request: AssistantRequest,
    response: Response,
):
    """Submit a question to the LLM and MCP assistant."""

    service = get_assistant_service()

    result = await service.ask(request)

    if not result.success:
        code = (
            result.error.code
            if result.error is not None
            else "internal_error"
        )

        response.status_code = ERROR_STATUS_CODES.get(
            code,
            500,
        )

    return result


@router.post("/sessions/{session_id}/reset")
async def reset_assistant_session(session_id: str):
    """Clear conversation history without changing the session ID."""

    service = get_assistant_service()

    try:
        await service.reset_session(session_id)

    except SessionNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Unknown assistant session.",
        )

    return {
        "session_id": session_id,
        "status": "reset",
    }


@router.delete("/sessions/{session_id}")
async def delete_assistant_session(session_id: str):
    """Delete a conversation and release its session capacity."""

    service = get_assistant_service()

    try:
        await service.delete_session(session_id)

    except SessionNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Unknown assistant session.",
        )

    return {
        "session_id": session_id,
        "status": "deleted",
    }
