
"""REST API integration for the RubbleLoop AI assistant."""

from functools import lru_cache

from fastapi import APIRouter, HTTPException, Response
from pydantic import model_validator

from rubbleloop.llm import (
    AssistantRequest,
    AssistantResponse,
    AssistantService,
    SessionNotFoundError,
)


from rubbleloop.backend.workspace_delivery import build_workspace_delivery
from rubbleloop.backend.workspace_schemas import WorkspaceDelivery


class WorkspaceAssistantResponse(AssistantResponse):
    """HTTP-only additive delivery metadata; the LLM service remains unchanged."""

    workspace: WorkspaceDelivery | None = None

    @model_validator(mode="after")
    def validate_workspace(self):
        if self.workspace is None:
            return self
        if (
            not self.success or self.validation is None
            or not self.validation.is_valid or not self.validation.has_evidence
            or self.validation.requires_clarification
        ):
            raise ValueError("Workspace delivery requires grounded evidence.")
        by_id = {item.analysis_id: item for item in self.analyses if item.status == "available"}
        seen = set()
        for group in self.workspace.groups:
            if group.analysis_id in seen:
                raise ValueError("Duplicate workspace group.")
            seen.add(group.analysis_id)
            original = self.visualization if group.analysis_id is None else by_id.get(group.analysis_id)
            if original is None:
                raise ValueError("Workspace group must refer to available analysis data.")
            if {item.reference_index for item in group.areas} != set(range(len(original.areas))):
                raise ValueError("Workspace area instructions do not match their references.")
            if {item.reference_index for item in group.layers} != set(range(len(original.layers))):
                raise ValueError("Workspace layer instructions do not match their references.")
        return self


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
    response_model=WorkspaceAssistantResponse,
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

    return WorkspaceAssistantResponse(
        **result.model_dump(),
        workspace=build_workspace_delivery(result),
    )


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
