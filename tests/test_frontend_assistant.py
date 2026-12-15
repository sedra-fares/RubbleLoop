"""Frontend assistant contract, session lifecycle and HTTP error tests."""

import io
import json
from urllib.error import HTTPError

import pytest

from frontend import api_client
from frontend.api_client import APIClient, APIError
from frontend.assistant_view import (
    ask_question, assistant_ready, clear_conversation, new_conversation, parse_reply,
)


def success(session_id="session-1"):
    return {
        "success": True, "session_id": session_id, "answer": "Estimated debris.",
        "model": "test-model", "provider": "gemini", "tools_used": ["get_debris_by_area"],
        "rounds": 2, "validation": {"is_valid": True, "has_evidence": True,
                                   "requires_clarification": False, "warnings": []},
        "error": None,
    }


def failure(code="rate_limit", session_id="session-1"):
    return {"success": False, "session_id": session_id, "answer": None,
            "error": {"code": code, "message": "Test error", "retryable": True}}


class FakeClient:
    base_url = "http://localhost:8000"

    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    def _reply(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response

    def post(self, path, payload):
        return self._reply("POST", path, payload)

    def get(self, path):
        return self._reply("GET", path)

    def delete(self, path):
        return self._reply("DELETE", path)


def test_followup_reuses_session_and_keeps_history():
    client = FakeClient(success(), success())
    state = new_conversation()
    ask_question(client, state, "  كم كمية الركام؟  ")
    ask_question(client, state, "What about its population?")
    assert client.calls == [
        ("POST", "/assistant/ask", {"question": "كم كمية الركام؟"}),
        ("POST", "/assistant/ask", {"question": "What about its population?", "session_id": "session-1"}),
    ]
    assert len(state["turns"]) == 2
    assert state["session_id"] == "session-1"
    assert state["turns"][0]["reply"]["tools_used"] == ["get_debris_by_area"]


def test_separate_conversations():
    first, second = new_conversation(), new_conversation()
    ask_question(FakeClient(success()), first, "Question")
    assert second == new_conversation()


@pytest.mark.parametrize("question", ["", "  ", "x" * 4001])
def test_invalid_question_is_not_sent(question):
    client = FakeClient()
    with pytest.raises(ValueError):
        ask_question(client, new_conversation(), question)
    assert client.calls == []


@pytest.mark.parametrize("field,value", [
    ("success", 1), ("answer", None), ("session_id", ""), ("session_id", "x" * 129),
    ("tools_used", [1]), ("rounds", True), ("rounds", 0), ("provider", None),
    ("model", ""), ("error", {}), ("validation", None),
    ("validation", {"is_valid": False, "has_evidence": True,
                    "requires_clarification": False, "warnings": []}),
])
def test_invalid_success_fields(field, value):
    payload = success()
    payload[field] = value
    with pytest.raises(ValueError):
        parse_reply(payload)


def test_clarification_and_no_evidence_are_preserved():
    reply = success()
    reply["validation"].update(has_evidence=False, requires_clarification=True, warnings=["Limited data"])
    reply["tools_used"] = []
    assert parse_reply(reply) == reply


def test_structured_http_error_keeps_allocated_session():
    client = FakeClient(APIError("HTTP 429", 429, failure()), success())
    state = new_conversation()
    turn = ask_question(client, state, "Question")
    assert turn["reply"]["error"]["code"] == "rate_limit"
    assert state["session_id"] == "session-1"
    ask_question(client, state, "Try again")
    assert client.calls[-1][2]["session_id"] == "session-1"


def test_invalid_session_requires_new_conversation():
    client = FakeClient(success(), APIError("HTTP 404", 404, failure("invalid_session")))
    state = new_conversation()
    ask_question(client, state, "Question")
    ask_question(client, state, "Follow-up")
    assert state["expired"] is True
    with pytest.raises(ValueError):
        ask_question(client, state, "Another question")
    clear_conversation(client, state)
    assert state == new_conversation()
    assert len(client.calls) == 2


@pytest.mark.parametrize("response", [APIError("Offline"), APIError("HTTP 422", 422, {"detail": []}), None, success("other")])
def test_bad_response_never_replaces_session(response):
    state = new_conversation()
    state["session_id"] = "session-1"
    client = FakeClient(response)
    turn = ask_question(client, state, "Question")
    assert turn["problem"]
    assert state["session_id"] == "session-1"
    assert len(client.calls) == 1


def test_new_conversation_releases_session():
    state = new_conversation()
    client = FakeClient(success(), {"status": "deleted", "session_id": "session-1"})
    ask_question(client, state, "Question")
    clear_conversation(client, state)
    assert state == new_conversation()
    assert client.calls[-1] == ("DELETE", "/assistant/sessions/session-1", None)


def test_new_conversation_accepts_missing_session():
    state = new_conversation()
    state["session_id"] = "session-1"
    clear_conversation(FakeClient(APIError("Not found", 404)), state)
    assert state == new_conversation()


@pytest.mark.parametrize("response", [APIError("Offline"), {"status": "deleted", "session_id": "other"}])
def test_failed_delete_retains_transcript(response):
    state = new_conversation()
    client = FakeClient(success(), response)
    ask_question(client, state, "Question")
    with pytest.raises((APIError, ValueError)):
        clear_conversation(client, state)
    assert state["session_id"] == "session-1"
    assert len(state["turns"]) == 1


@pytest.mark.parametrize("ready", [True, False])
def test_readiness(ready):
    client = FakeClient({"status": "ready" if ready else "unavailable", "ready": ready})
    assert assistant_ready(client) is ready
    assert client.calls == [("GET", "/assistant/health", None)]


@pytest.mark.parametrize("payload", [None, {"ready": "yes"}, {"status": "unavailable", "ready": True}])
def test_bad_readiness(payload):
    with pytest.raises(ValueError):
        assistant_ready(FakeClient(payload))


def test_http_post_unicode_json(monkeypatch):
    def fake_urlopen(request, timeout):
        assert request.get_method() == "POST"
        assert request.full_url.endswith("/assistant/ask")
        assert request.get_header("Content-type") == "application/json"
        assert json.loads(request.data) == {"question": "ما كمية الركام؟"}
        return io.BytesIO(json.dumps(success()).encode())
    monkeypatch.setattr(api_client, "urlopen", fake_urlopen)
    assert APIClient().post("/assistant/ask", {"question": "ما كمية الركام؟"}) == success()


def test_http_delete(monkeypatch):
    def fake_urlopen(request, timeout):
        assert request.get_method() == "DELETE"
        assert request.full_url.endswith("/assistant/sessions/session-1")
        assert request.data is None
        return io.BytesIO(b'{"status":"deleted","session_id":"session-1"}')
    monkeypatch.setattr(api_client, "urlopen", fake_urlopen)
    assert APIClient().delete("/assistant/sessions/session-1")["status"] == "deleted"


def test_http_preserves_structured_error(monkeypatch):
    payload = failure()
    def fake_urlopen(request, timeout):
        raise HTTPError(request.full_url, 429, "Rate limit", {}, io.BytesIO(json.dumps(payload).encode()))
    monkeypatch.setattr(api_client, "urlopen", fake_urlopen)
    with pytest.raises(APIError) as error:
        APIClient().post("/assistant/ask", {"question": "Question"})
    assert error.value.status_code == 429
    assert error.value.payload == payload
