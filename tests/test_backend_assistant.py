
"""Tests for the assistant REST API integration."""

import pytest

from fastapi.testclient import TestClient

from rubbleloop.backend import assistant, main

from rubbleloop.llm import (
    AssistantResponse,
    AssistantErrorResponse,
    AssistantValidationResponse,
    SessionNotFoundError,
)


client = TestClient(main.app)


class FakeAssistantService:
    """Simulated assistant without external API calls."""

    is_ready = True

    def __init__(self):
        self.requests = []
        self.reset_sessions = []
        self.deleted_sessions = []
        self.error_code = None

    async def ask(self, request):
        self.requests.append(request)

        if self.error_code:
            return AssistantResponse(
                success=False,
                session_id=request.session_id,
                error=AssistantErrorResponse(
                    code=self.error_code,
                    message="Assistant request failed.",
                    retryable=False,
                ),
            )

        return AssistantResponse(
            success=True,
            session_id=request.session_id or "session-123",
            answer="Test spatial analysis answer.",
            model="test-model",
            provider="gemini",
            tools_used=["resolve_location"],
            rounds=1,
            validation=AssistantValidationResponse(
                is_valid=True,
                has_evidence=True,
                requires_clarification=False,
                warnings=[],
            ),
        )

    async def reset_session(self, session_id):
        if session_id != "session-123":
            raise SessionNotFoundError()

        self.reset_sessions.append(session_id)

    async def delete_session(self, session_id):
        if session_id != "session-123":
            raise SessionNotFoundError()

        self.deleted_sessions.append(session_id)


@pytest.fixture
def service(monkeypatch):
    fake = FakeAssistantService()

    monkeypatch.setattr(
        assistant,
        "get_assistant_service",
        lambda: fake,
    )

    return fake


def test_assistant_health(service):
    response = client.get("/assistant/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ready",
        "ready": True,
    }


def test_assistant_unavailable(service):
    service.is_ready = False

    response = client.get("/assistant/health")

    assert response.json() == {
        "status": "unavailable",
        "ready": False,
    }


def test_ask_assistant(service):
    response = client.post(
        "/assistant/ask",
        json={
            "question": "How much debris is in Jabalia?"
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["success"] is True
    assert data["session_id"] == "session-123"
    assert data["answer"] == "Test spatial analysis answer."
    assert data["provider"] == "gemini"
    assert data["validation"]["has_evidence"] is True
    assert data["tools_used"] == ["resolve_location"]
    assert data["error"] is None


def test_followup_question(service):
    response = client.post(
        "/assistant/ask",
        json={
            "question": "What about its population?",
            "session_id": "session-123",
        },
    )

    assert response.status_code == 200
    assert response.json()["session_id"] == "session-123"
    assert service.requests[0].session_id == "session-123"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": ""},
        {"question": "   "},
        {"question": 123},
        {"question": "x" * 4001},
        {"question": "Hello", "session_id": ""},
        {"question": "Hello", "unexpected": True},
    ],
)
def test_invalid_assistant_request(service, payload):
    response = client.post(
        "/assistant/ask",
        json=payload,
    )

    assert response.status_code == 422
    assert service.requests == []


@pytest.mark.parametrize(
    "code,status",
    [
        ("invalid_question", 422),
        ("invalid_session", 404),
        ("session_limit", 503),
        ("rate_limit", 429),
        ("timeout", 504),
        ("service_unavailable", 503),
        ("processing_limit", 422),
        ("configuration_error", 503),
        ("internal_error", 500),
    ],
)
def test_assistant_error_mapping(service, code, status):
    service.error_code = code

    response = client.post(
        "/assistant/ask",
        json={"question": "Test question"},
    )

    assert response.status_code == status

    data = response.json()

    assert data["success"] is False
    assert data["error"]["code"] == code
    assert data["answer"] is None


def test_reset_session(service):
    response = client.post(
        "/assistant/sessions/session-123/reset"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "reset"
    assert service.reset_sessions == ["session-123"]


def test_delete_session(service):
    response = client.delete(
        "/assistant/sessions/session-123"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "deleted"
    assert service.deleted_sessions == ["session-123"]


def test_reset_unknown_session(service):
    response = client.post(
        "/assistant/sessions/invalid/reset"
    )

    assert response.status_code == 404


def test_delete_unknown_session(service):
    response = client.delete(
        "/assistant/sessions/invalid"
    )

    assert response.status_code == 404


def test_openapi_assistant_routes():
    paths = client.get("/openapi.json").json()["paths"]

    assert "get" in paths["/assistant/health"]
    assert "post" in paths["/assistant/ask"]

    assert "post" in paths[
        "/assistant/sessions/{session_id}/reset"
    ]

    assert "delete" in paths[
        "/assistant/sessions/{session_id}"
    ]
