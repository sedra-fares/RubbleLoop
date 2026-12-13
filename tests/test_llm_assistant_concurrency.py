
"""Concurrency and isolation tests for the assistant service."""

import asyncio

import pytest

from rubbleloop.llm import (
    AssistantRequest,
    AssistantService,
    SessionManager,
    SessionNotFoundError,
)
from rubbleloop.llm.conversation import ConversationTurn
from rubbleloop.llm.orchestrator import AssistantResult
from rubbleloop.llm.response_validation import ResponseValidation


class ConcurrentAssistant:
    """Simulated assistant that tracks overlapping requests."""

    def __init__(self):
        self.active_requests = 0
        self.max_active_requests = 0
        self.observations = []

    async def ask(self, question, *, context=None):
        self.active_requests += 1

        self.max_active_requests = max(
            self.max_active_requests,
            self.active_requests,
        )

        try:
            previous_questions = [
                turn.question
                for turn in context.turns
            ]

            await asyncio.sleep(0.01)

            self.observations.append(
                {
                    "question": question,
                    "previous_questions": previous_questions,
                }
            )

            answer = f"Answer for: {question}"

            context.add_turn(
                ConversationTurn(
                    question=question,
                    answer=answer,
                )
            )

            return AssistantResult(
                question=question,
                answer=answer,
                model="test-model",
                provider="test-provider",
                tool_calls=(),
                tool_results=(),
                rounds=1,
                validation=ResponseValidation(
                    is_valid=True,
                    has_evidence=False,
                    requires_clarification=False,
                ),
            )

        finally:
            self.active_requests -= 1


@pytest.fixture
def assistant():
    return ConcurrentAssistant()


@pytest.fixture
def service(assistant):
    return AssistantService(
        assistant=assistant,
        session_manager=SessionManager(
            max_sessions=10,
            max_turns=10,
        ),
    )


async def ask(service, question, session_id=None):
    return await service.ask(
        AssistantRequest(
            question=question,
            session_id=session_id,
        )
    )


# --------------------------------------------------
# Concurrent requests within the same session
# --------------------------------------------------


def test_same_session_requests_are_serialized(
    service,
    assistant,
):
    async def scenario():
        session = (
            service.session_manager.create_session()
        )

        responses = await asyncio.gather(
            ask(service, "Question A", session.session_id),
            ask(service, "Question B", session.session_id),
            ask(service, "Question C", session.session_id),
        )

        assert all(
            response.success
            for response in responses
        )

        assert assistant.max_active_requests == 1
        assert session.context.turn_count == 3

    asyncio.run(scenario())


def test_same_session_preserves_request_order(
    service,
):
    async def scenario():
        session = (
            service.session_manager.create_session()
        )

        await asyncio.gather(
            ask(service, "First", session.session_id),
            ask(service, "Second", session.session_id),
            ask(service, "Third", session.session_id),
        )

        questions = [
            turn.question
            for turn in session.context.turns
        ]

        assert questions == [
            "First",
            "Second",
            "Third",
        ]

    asyncio.run(scenario())


def test_concurrent_followups_see_previous_turns(
    service,
    assistant,
):
    async def scenario():
        session = (
            service.session_manager.create_session()
        )

        await asyncio.gather(
            ask(service, "First", session.session_id),
            ask(service, "Second", session.session_id),
            ask(service, "Third", session.session_id),
        )

        assert assistant.observations == [
            {
                "question": "First",
                "previous_questions": [],
            },
            {
                "question": "Second",
                "previous_questions": ["First"],
            },
            {
                "question": "Third",
                "previous_questions": [
                    "First",
                    "Second",
                ],
            },
        ]

    asyncio.run(scenario())


def test_concurrent_requests_respect_history_limit(
    assistant,
):
    async def scenario():
        service = AssistantService(
            assistant=assistant,
            session_manager=SessionManager(
                max_turns=2,
            ),
        )

        session = (
            service.session_manager.create_session()
        )

        responses = await asyncio.gather(
            *[
                ask(
                    service,
                    f"Question {index}",
                    session.session_id,
                )
                for index in range(5)
            ]
        )

        assert all(
            response.success
            for response in responses
        )

        assert session.context.turn_count == 2

        assert [
            turn.question
            for turn in session.context.turns
        ] == [
            "Question 3",
            "Question 4",
        ]

    asyncio.run(scenario())


# --------------------------------------------------
# Concurrent independent sessions
# --------------------------------------------------


def test_different_sessions_can_run_concurrently(
    service,
    assistant,
):
    async def scenario():
        responses = await asyncio.gather(
            ask(service, "Jabalia"),
            ask(service, "Rafah"),
            ask(service, "Gaza"),
        )

        assert all(
            response.success
            for response in responses
        )

        assert assistant.max_active_requests > 1

        assert len({
            response.session_id
            for response in responses
        }) == 3

    asyncio.run(scenario())


def test_concurrent_sessions_have_isolated_history(
    service,
    assistant,
):
    async def scenario():
        first, second = await asyncio.gather(
            ask(service, "Jabalia debris"),
            ask(service, "Rafah debris"),
        )

        followups = await asyncio.gather(
            ask(
                service,
                "Jabalia population",
                first.session_id,
            ),
            ask(
                service,
                "Rafah population",
                second.session_id,
            ),
        )

        assert all(
            response.success
            for response in followups
        )

        observations = {
            item["question"]: item["previous_questions"]
            for item in assistant.observations
        }

        assert observations["Jabalia population"] == [
            "Jabalia debris"
        ]

        assert observations["Rafah population"] == [
            "Rafah debris"
        ]

    asyncio.run(scenario())


def test_concurrent_session_creation_respects_capacity(
    assistant,
):
    async def scenario():
        service = AssistantService(
            assistant=assistant,
            session_manager=SessionManager(
                max_sessions=2,
            ),
        )

        responses = await asyncio.gather(
            *[
                ask(service, f"Question {index}")
                for index in range(5)
            ]
        )

        successes = [
            response
            for response in responses
            if response.success
        ]

        failures = [
            response
            for response in responses
            if not response.success
        ]

        assert len(successes) == 2
        assert len(failures) == 3

        assert all(
            response.error.code == "session_limit"
            for response in failures
        )

        assert (
            service.session_manager.session_count
            == 2
        )

    asyncio.run(scenario())


# --------------------------------------------------
# Reset and deletion coordination
# --------------------------------------------------


def test_reset_waits_for_session_lock(service):
    async def scenario():
        first = await ask(service, "First")

        session = service.session_manager.get_session(
            first.session_id
        )

        await session.lock.acquire()

        try:
            reset = asyncio.create_task(
                service.reset_session(
                    session.session_id
                )
            )

            await asyncio.sleep(0)

            assert not reset.done()
            assert session.context.turn_count == 1

        finally:
            session.lock.release()

        await reset

        assert session.context.turn_count == 0

    asyncio.run(scenario())


def test_delete_waits_for_session_lock(service):
    async def scenario():
        session = (
            service.session_manager.create_session()
        )

        await session.lock.acquire()

        try:
            deletion = asyncio.create_task(
                service.delete_session(
                    session.session_id
                )
            )

            await asyncio.sleep(0)

            assert not deletion.done()

            assert (
                service.session_manager.session_count
                == 1
            )

        finally:
            session.lock.release()

        await deletion

        assert (
            service.session_manager.session_count
            == 0
        )

    asyncio.run(scenario())


def test_reset_after_queued_request(service):
    async def scenario():
        session = (
            service.session_manager.create_session()
        )

        await session.lock.acquire()

        try:
            request = asyncio.create_task(
                ask(
                    service,
                    "Question before reset",
                    session.session_id,
                )
            )

            await asyncio.sleep(0)

            reset = asyncio.create_task(
                service.reset_session(
                    session.session_id
                )
            )

            await asyncio.sleep(0)

        finally:
            session.lock.release()

        response = await request
        await reset

        assert response.success
        assert session.context.turn_count == 0

    asyncio.run(scenario())


def test_request_after_queued_reset(
    service,
    assistant,
):
    async def scenario():
        first = await ask(service, "Old question")

        session = service.session_manager.get_session(
            first.session_id
        )

        await session.lock.acquire()

        try:
            reset = asyncio.create_task(
                service.reset_session(
                    session.session_id
                )
            )

            await asyncio.sleep(0)

            request = asyncio.create_task(
                ask(
                    service,
                    "New question",
                    session.session_id,
                )
            )

            await asyncio.sleep(0)

        finally:
            session.lock.release()

        await reset
        response = await request

        assert response.success
        assert session.context.turn_count == 1

        assert (
            assistant.observations[-1]["previous_questions"]
            == []
        )

    asyncio.run(scenario())


def test_request_rejected_after_queued_deletion(
    service,
    assistant,
):
    async def scenario():
        session = (
            service.session_manager.create_session()
        )

        await session.lock.acquire()

        try:
            deletion = asyncio.create_task(
                service.delete_session(
                    session.session_id
                )
            )

            await asyncio.sleep(0)

            request = asyncio.create_task(
                ask(
                    service,
                    "Question after deletion",
                    session.session_id,
                )
            )

            await asyncio.sleep(0)

        finally:
            session.lock.release()

        await deletion
        response = await request

        assert not response.success
        assert response.error.code == "invalid_session"
        assert assistant.observations == []

    asyncio.run(scenario())


def test_reset_rejected_after_queued_deletion(
    service,
):
    async def scenario():
        session = (
            service.session_manager.create_session()
        )

        await session.lock.acquire()

        try:
            deletion = asyncio.create_task(
                service.delete_session(
                    session.session_id
                )
            )

            await asyncio.sleep(0)

            reset = asyncio.create_task(
                service.reset_session(
                    session.session_id
                )
            )

            await asyncio.sleep(0)

        finally:
            session.lock.release()

        await deletion

        with pytest.raises(SessionNotFoundError):
            await reset

    asyncio.run(scenario())


def test_concurrent_duplicate_deletion(service):
    async def scenario():
        session = (
            service.session_manager.create_session()
        )

        results = await asyncio.gather(
            service.delete_session(
                session.session_id
            ),
            service.delete_session(
                session.session_id
            ),
            return_exceptions=True,
        )

        assert sum(
            result is None
            for result in results
        ) == 1

        assert sum(
            isinstance(
                result,
                SessionNotFoundError,
            )
            for result in results
        ) == 1

        assert (
            service.session_manager.session_count
            == 0
        )

    asyncio.run(scenario())


# --------------------------------------------------
# Cancellation handling
# --------------------------------------------------


def test_cancelled_waiting_request_does_not_block_session(
    service,
):
    async def scenario():
        session = (
            service.session_manager.create_session()
        )

        await session.lock.acquire()

        try:
            request = asyncio.create_task(
                ask(
                    service,
                    "Cancelled question",
                    session.session_id,
                )
            )

            await asyncio.sleep(0)

            request.cancel()

            with pytest.raises(asyncio.CancelledError):
                await request

        finally:
            session.lock.release()

        response = await asyncio.wait_for(
            ask(
                service,
                "Next question",
                session.session_id,
            ),
            timeout=2,
        )

        assert response.success
        assert session.context.turn_count == 1

        assert (
            session.context.latest_turn.question
            == "Next question"
        )

    asyncio.run(scenario())


def test_cancelled_active_request_releases_lock(
    service,
    assistant,
):
    async def scenario():
        session = (
            service.session_manager.create_session()
        )

        request = asyncio.create_task(
            ask(
                service,
                "Cancelled active question",
                session.session_id,
            )
        )

        await asyncio.sleep(0)

        assert assistant.active_requests == 1

        request.cancel()

        with pytest.raises(asyncio.CancelledError):
            await request

        assert not session.lock.locked()
        assert assistant.active_requests == 0

        response = await asyncio.wait_for(
            ask(
                service,
                "Next question",
                session.session_id,
            ),
            timeout=2,
        )

        assert response.success
        assert session.context.turn_count == 1

    asyncio.run(scenario())
