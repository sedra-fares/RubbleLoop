"""Streamlit chat interface for the existing RubbleLoop assistant API."""

from urllib.parse import quote
from unicodedata import bidirectional

from frontend.response_view import coverage_note

import streamlit as st

from frontend.api_client import APIError


STATE_KEY = "rubbleloop_assistant_conversations"
MAX_QUESTION_LENGTH = 4000
ERROR_CODES = {
    "invalid_question", "invalid_session", "session_limit", "rate_limit",
    "timeout", "service_unavailable", "processing_limit",
    "configuration_error", "internal_error",
}


def new_conversation():
    """Keep the browser transcript separate from the backend context."""
    return {"session_id": None, "turns": [], "expired": False}


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def _string_list(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _valid_session_id(value):
    return _nonempty(value) and len(value) <= 128 and value == value.strip()


def parse_reply(payload, expected_session=None):
    """Validate the fields displayed or reused by the frontend."""
    if not isinstance(payload, dict) or type(payload.get("success")) is not bool:
        raise ValueError("Unexpected assistant response format.")

    session_id = payload.get("session_id")
    if session_id is not None and (
        not _valid_session_id(session_id)
        or (expected_session is not None and session_id != expected_session)
    ):
        raise ValueError("Unexpected assistant session identifier.")

    if payload["success"]:
        validation = payload.get("validation")
        if not (
            _valid_session_id(session_id)
            and _nonempty(payload.get("answer"))
            and _nonempty(payload.get("model"))
            and _nonempty(payload.get("provider"))
            and payload.get("error") is None
            and _string_list(payload.get("tools_used"))
            and type(payload.get("rounds")) is int
            and payload["rounds"] >= 1
            and isinstance(validation, dict)
            and validation.get("is_valid") is True
            and type(validation.get("has_evidence")) is bool
            and type(validation.get("requires_clarification")) is bool
            and _string_list(validation.get("warnings"))
        ):
            raise ValueError("Unexpected assistant success response.")
    else:
        error = payload.get("error")
        if not (
            isinstance(error, dict)
            and isinstance(error.get("code"), str)
            and error["code"] in ERROR_CODES
            and _nonempty(error.get("message"))
            and type(error.get("retryable")) is bool
            and payload.get("answer") is None
        ):
            raise ValueError("Unexpected assistant error response.")
    return payload


def ask_question(client, conversation, question):
    """Submit one turn; never automatically retry or replay a question."""
    question = question.strip()
    if not question or len(question) > MAX_QUESTION_LENGTH:
        raise ValueError("Enter a question between 1 and 4,000 characters.")
    if conversation["expired"]:
        raise ValueError("Start a new conversation before asking another question.")

    session_id = conversation["session_id"]
    request = {"question": question}
    if session_id is not None:
        request["session_id"] = session_id

    turn = {"question": question, "reply": None, "problem": None}
    try:
        try:
            payload = client.post("/assistant/ask", request)
        except APIError as error:
            # Non-2xx assistant responses still contain the public error contract.
            if not isinstance(error.payload, dict) or error.payload.get("success") is not False:
                raise
            payload = error.payload
        reply = parse_reply(payload, session_id)
    except APIError as error:
        status = f" (HTTP {error.status_code})" if error.status_code else ""
        turn["problem"] = (
            f"Assistant request failed{status}. Check the backend connection "
            "and assistant configuration. The request was not automatically retried."
        )
    except ValueError:
        turn["problem"] = "The assistant returned an unexpected response format."
    else:
        turn["reply"] = reply
        if not reply["success"] and reply["error"]["code"] == "invalid_session":
            conversation["expired"] = True
        elif reply.get("session_id") is not None:
            # The service can allocate a session even when a provider call fails.
            conversation["session_id"] = reply["session_id"]

    conversation["turns"].append(turn)
    return turn


def clear_conversation(client, conversation):
    """Release the backend session before clearing the local transcript."""
    session_id = conversation["session_id"]
    if session_id is not None and not conversation["expired"]:
        try:
            result = client.delete(f"/assistant/sessions/{quote(session_id, safe='')}")
        except APIError as error:
            if error.status_code != 404:
                raise
        else:
            if not isinstance(result, dict) or (
                result.get("status") != "deleted" or result.get("session_id") != session_id
            ):
                raise ValueError("Unexpected session deletion response.")
    conversation.update(new_conversation())


def assistant_ready(client):
    """Read local initialization status, not external Gemini connectivity."""
    payload = client.get("/assistant/health")
    if not isinstance(payload, dict) or type(payload.get("ready")) is not bool:
        raise ValueError("Unexpected assistant health response.")
    if payload.get("status") != ("ready" if payload["ready"] else "unavailable"):
        raise ValueError("Unexpected assistant health response.")
    return payload["ready"]


def text_direction(value):
    for letter in value:
        direction = bidirectional(letter)
        if direction in ("R", "AL", "L"):
            return "ltr" if direction == "L" else "rtl"
    return "ltr"


def render_turn(turn, *, mapped=False, avatar=None, index=0):
    with st.chat_message("user"):
        with st.container(key=f"rl_{text_direction(turn['question'])}_question_{index}"):
            st.text(turn["question"])
    with st.chat_message("assistant", avatar=avatar):
        if turn["problem"]:
            st.error(turn["problem"])
            return
        reply = turn["reply"]
        if not reply["success"]:
            error = reply["error"]
            st.error(error["message"])
            st.caption(f"Error: {error['code']}")
            if error["retryable"]:
                st.caption("You can submit the question again manually when ready.")
            return

        with st.container(key=f"rl_{text_direction(reply['answer'])}_reply_{index}"):
            st.markdown(reply["answer"], unsafe_allow_html=False)
        note = coverage_note(reply)
        if note:
            st.caption(note)
        if mapped:
            label = "Area on map" if mapped == "area" else "Results on map"
            st.html(f'<span class="rl-map-badge">✓ {label}</span>')
        validation = reply["validation"]
        if validation["requires_clarification"]:
            st.info("The assistant requests clarification before continuing.")
        if not validation["has_evidence"]:
            st.caption("No spatial tool evidence was reported for this answer.")
        for warning in validation["warnings"]:
            st.warning(warning)
        with st.expander("Answer details"):
            st.text(f"Provider: {reply['provider']}")
            st.text(f"Model: {reply['model']}")
            st.text(f"Tool-processing rounds: {reply['rounds']}")
            st.text("Tools used: " + (", ".join(reply["tools_used"]) or "None"))
            st.text("Evidence reported: " + ("Yes" if validation["has_evidence"] else "No"))
            st.text("Backend validation: Passed")


def show_assistant(client, connected):
    """Display chat history and send questions only on explicit submission."""
    st.title("AI Assistant")
    st.write("Ask questions in Arabic or English about the configured spatial datasets and analyses.")
    st.caption("Answers depend on available datasets and backend validation. They are exploratory, not verified current conditions or operational safety advice.")

    conversations = st.session_state.setdefault(STATE_KEY, {})
    conversation = conversations.setdefault(client.base_url, new_conversation())

    ready = False
    if connected:
        try:
            ready = assistant_ready(client)
        except (APIError, ValueError):
            st.warning("Assistant readiness could not be checked. Refresh the connection.")
        else:
            if ready:
                st.success("Assistant ready (local initialization)")
                st.caption("Provider availability and quota are checked when a question is submitted.")
            else:
                st.warning("Assistant unavailable. Check the backend LLM configuration and restart the backend if needed.")
    else:
        st.warning("Backend unavailable. Start FastAPI and refresh the connection.")

    if st.button("New conversation", disabled=not connected and bool(conversation["session_id"]) and not conversation["expired"]):
        try:
            clear_conversation(client, conversation)
        except (APIError, ValueError):
            st.error("Could not clear the backend session. Your conversation was retained; try again after reconnecting.")
        else:
            st.rerun()

    st.caption("Conversation history is kept in this browser session; backend context is bounded and lost on backend restart. New conversation clears the current chat.")
    if conversation["expired"]:
        st.warning("This backend session no longer exists. Start a new conversation to continue; the previous context is unavailable.")

    if not conversation["turns"]:
        st.markdown("**Example questions**")
        st.write("How much debris is in Jabalia?")
        st.write("What are the main limitations of the population estimates?")
        st.write("ما توزيع أضرار المباني في قطاع غزة؟")

    for turn in conversation["turns"]:
        render_turn(turn)

    question = st.chat_input(
        "Ask a spatial question / اطرح سؤالًا",
        max_chars=MAX_QUESTION_LENGTH,
        disabled=not ready or conversation["expired"],
        key="rubbleloop_assistant_question",
    )
    if question:
        try:
            with st.spinner("Analyzing your question..."):
                ask_question(client, conversation, question)
        except ValueError as error:
            st.warning(str(error))
        else:
            st.rerun()
