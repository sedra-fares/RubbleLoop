
"""Tests for assistant conversation session management."""

import asyncio
from uuid import UUID

import pytest

from rubbleloop.llm.conversation import (
    ConversationContext,
    ConversationTurn,
)
from rubbleloop.llm.session_manager import (
    AssistantSession,
    SessionManager,
    SessionError,
    SessionNotFoundError,
    SessionLimitError,
)


@pytest.fixture
def manager():
    return SessionManager(
        max_sessions=3,
        max_turns=3,
    )


def add_turn(session, question="Example question"):
    session.context.add_turn(
        ConversationTurn(
            question=question,
            answer="Example answer",
        )
    )


# --------------------------------------------------
# Initialization
# --------------------------------------------------


def test_default_configuration():
    manager = SessionManager()

    assert manager.max_sessions == 100
    assert manager.max_turns == 10
    assert manager.session_count == 0


def test_custom_configuration(manager):
    assert manager.max_sessions == 3
    assert manager.max_turns == 3


@pytest.mark.parametrize(
    "value",
    [0, -1, True, False, 1.5, "10", None],
)
def test_invalid_max_sessions(value):
    with pytest.raises(ValueError):
        SessionManager(max_sessions=value)


@pytest.mark.parametrize(
    "value",
    [0, -1, True, False, 1.5, "10", None],
)
def test_invalid_max_turns(value):
    with pytest.raises(ValueError):
        SessionManager(max_turns=value)


def test_session_exception_hierarchy():
    assert issubclass(
        SessionNotFoundError,
        SessionError,
    )

    assert issubclass(
        SessionLimitError,
        SessionError,
    )

    assert issubclass(
        SessionError,
        RuntimeError,
    )


# --------------------------------------------------
# Session creation
# --------------------------------------------------


def test_create_session(manager):
    session = manager.create_session()

    assert isinstance(session, AssistantSession)
    assert isinstance(
        session.context,
        ConversationContext,
    )
    assert isinstance(session.lock, asyncio.Lock)

    assert session.context.turn_count == 0
    assert manager.session_count == 1


def test_session_id_format(manager):
    session = manager.create_session()

    assert len(session.session_id) == 32

    parsed = UUID(hex=session.session_id)

    assert parsed.version == 4
    assert parsed.hex == session.session_id


def test_unique_session_ids(manager):
    sessions = [
        manager.create_session()
        for _ in range(3)
    ]

    identifiers = {
        session.session_id
        for session in sessions
    }

    assert len(identifiers) == 3
    assert manager.session_count == 3


def test_session_contexts_are_independent(manager):
    first = manager.create_session()
    second = manager.create_session()

    assert first.context is not second.context


def test_session_locks_are_independent(manager):
    first = manager.create_session()
    second = manager.create_session()

    assert first.lock is not second.lock


# --------------------------------------------------
# Session retrieval
# --------------------------------------------------


def test_get_existing_session(manager):
    session = manager.create_session()

    retrieved = manager.get_session(
        session.session_id
    )

    assert retrieved is session


@pytest.mark.parametrize(
    "session_id",
    [
        "",
        "   ",
        "\n\t",
        None,
        123,
        True,
        [],
        {},
        "nonexistent-session",
    ],
)
def test_invalid_session_retrieval(
    manager,
    session_id,
):
    with pytest.raises(SessionNotFoundError):
        manager.get_session(session_id)


def test_invalid_retrieval_does_not_create_session(
    manager,
):
    with pytest.raises(SessionNotFoundError):
        manager.get_session("unknown-session")

    assert manager.session_count == 0


def test_get_or_create_new_session(manager):
    session = manager.get_or_create()

    assert manager.session_count == 1
    assert manager.get_session(
        session.session_id
    ) is session


def test_get_or_create_explicit_none(manager):
    session = manager.get_or_create(None)

    assert manager.session_count == 1
    assert session.session_id


def test_get_or_create_existing_session(manager):
    session = manager.create_session()

    retrieved = manager.get_or_create(
        session.session_id
    )

    assert retrieved is session
    assert manager.session_count == 1


def test_get_or_create_unknown_session(manager):
    with pytest.raises(SessionNotFoundError):
        manager.get_or_create("unknown-session")

    assert manager.session_count == 0


def test_get_or_create_blank_session(manager):
    with pytest.raises(SessionNotFoundError):
        manager.get_or_create("")

    assert manager.session_count == 0


# --------------------------------------------------
# Capacity management
# --------------------------------------------------


def test_session_capacity(manager):
    for _ in range(3):
        manager.create_session()

    assert manager.session_count == 3

    with pytest.raises(SessionLimitError):
        manager.create_session()

    assert manager.session_count == 3


def test_get_or_create_respects_capacity(manager):
    for _ in range(3):
        manager.create_session()

    with pytest.raises(SessionLimitError):
        manager.get_or_create()


def test_existing_session_available_at_capacity(
    manager,
):
    first = manager.create_session()

    manager.create_session()
    manager.create_session()

    retrieved = manager.get_or_create(
        first.session_id
    )

    assert retrieved is first
    assert manager.session_count == 3


def test_single_session_capacity():
    manager = SessionManager(max_sessions=1)

    manager.create_session()

    with pytest.raises(SessionLimitError):
        manager.create_session()


# --------------------------------------------------
# Conversation history and isolation
# --------------------------------------------------


def test_session_history_is_retained(manager):
    session = manager.create_session()

    add_turn(session, "First question")
    add_turn(session, "Second question")

    retrieved = manager.get_session(
        session.session_id
    )

    assert retrieved.context.turn_count == 2

    assert (
        retrieved.context.latest_turn.question
        == "Second question"
    )


def test_conversation_isolation(manager):
    first = manager.create_session()
    second = manager.create_session()

    add_turn(first, "Question about Jabalia")
    add_turn(second, "Question about Rafah")

    assert first.context.turn_count == 1
    assert second.context.turn_count == 1

    assert (
        first.context.latest_turn.question
        == "Question about Jabalia"
    )

    assert (
        second.context.latest_turn.question
        == "Question about Rafah"
    )


def test_new_session_has_no_previous_history(
    manager,
):
    first = manager.create_session()

    add_turn(first)

    second = manager.create_session()

    assert second.context.turn_count == 0
    assert second.context.latest_turn is None


def test_history_limit(manager):
    session = manager.create_session()

    for index in range(5):
        add_turn(
            session,
            f"Question {index}",
        )

    assert session.context.turn_count == 3

    questions = [
        turn.question
        for turn in session.context.turns
    ]

    assert questions == [
        "Question 2",
        "Question 3",
        "Question 4",
    ]


def test_single_turn_history():
    manager = SessionManager(max_turns=1)

    session = manager.create_session()

    add_turn(session, "First question")
    add_turn(session, "Second question")

    assert session.context.turn_count == 1

    assert (
        session.context.latest_turn.question
        == "Second question"
    )


def test_manager_instances_are_independent():
    first_manager = SessionManager()
    second_manager = SessionManager()

    session = first_manager.create_session()

    assert first_manager.session_count == 1
    assert second_manager.session_count == 0

    with pytest.raises(SessionNotFoundError):
        second_manager.get_session(
            session.session_id
        )


# --------------------------------------------------
# Session reset
# --------------------------------------------------


def test_reset_session(manager):
    session = manager.create_session()

    add_turn(session)
    add_turn(session)

    asyncio.run(
        manager.reset_session(
            session.session_id
        )
    )

    assert session.context.turn_count == 0
    assert manager.session_count == 1


def test_reset_preserves_session_identity(manager):
    session = manager.create_session()

    asyncio.run(
        manager.reset_session(
            session.session_id
        )
    )

    assert manager.get_session(
        session.session_id
    ) is session


def test_reset_empty_session(manager):
    session = manager.create_session()

    asyncio.run(
        manager.reset_session(
            session.session_id
        )
    )

    assert session.context.turn_count == 0


def test_reset_does_not_affect_other_sessions(
    manager,
):
    first = manager.create_session()
    second = manager.create_session()

    add_turn(first)
    add_turn(second)

    asyncio.run(
        manager.reset_session(
            first.session_id
        )
    )

    assert first.context.turn_count == 0
    assert second.context.turn_count == 1


def test_reset_unknown_session(manager):
    with pytest.raises(SessionNotFoundError):
        asyncio.run(
            manager.reset_session(
                "unknown-session"
            )
        )


def test_session_reusable_after_reset(manager):
    session = manager.create_session()

    add_turn(session, "Old question")

    asyncio.run(
        manager.reset_session(
            session.session_id
        )
    )

    add_turn(session, "New question")

    assert session.context.turn_count == 1

    assert (
        session.context.latest_turn.question
        == "New question"
    )


# --------------------------------------------------
# Session deletion
# --------------------------------------------------


def test_delete_session(manager):
    session = manager.create_session()

    asyncio.run(
        manager.delete_session(
            session.session_id
        )
    )

    assert manager.session_count == 0

    with pytest.raises(SessionNotFoundError):
        manager.get_session(session.session_id)


def test_delete_clears_conversation_history(manager):
    session = manager.create_session()

    add_turn(session)

    asyncio.run(
        manager.delete_session(
            session.session_id
        )
    )

    assert session.context.turn_count == 0


def test_delete_unknown_session(manager):
    with pytest.raises(SessionNotFoundError):
        asyncio.run(
            manager.delete_session(
                "unknown-session"
            )
        )


def test_delete_does_not_affect_other_sessions(
    manager,
):
    first = manager.create_session()
    second = manager.create_session()

    add_turn(second)

    asyncio.run(
        manager.delete_session(
            first.session_id
        )
    )

    assert manager.session_count == 1

    assert manager.get_session(
        second.session_id
    ) is second

    assert second.context.turn_count == 1


def test_delete_recovers_capacity(manager):
    first = manager.create_session()

    manager.create_session()
    manager.create_session()

    asyncio.run(
        manager.delete_session(
            first.session_id
        )
    )

    replacement = manager.create_session()

    assert manager.session_count == 3

    assert (
        replacement.session_id
        != first.session_id
    )


def test_deleted_session_cannot_be_reused(manager):
    session = manager.create_session()

    asyncio.run(
        manager.delete_session(
            session.session_id
        )
    )

    with pytest.raises(SessionNotFoundError):
        manager.get_or_create(
            session.session_id
        )


def test_deleted_session_cannot_be_reset(manager):
    session = manager.create_session()

    async def scenario():
        await manager.delete_session(
            session.session_id
        )

        with pytest.raises(SessionNotFoundError):
            await manager.reset_session(
                session.session_id
            )

    asyncio.run(scenario())


def test_repeated_deletion_rejected(manager):
    session = manager.create_session()

    async def scenario():
        await manager.delete_session(
            session.session_id
        )

        with pytest.raises(SessionNotFoundError):
            await manager.delete_session(
                session.session_id
            )

    asyncio.run(scenario())
