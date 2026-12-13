
"""In-memory conversation session management."""

import asyncio

from dataclasses import dataclass, field
from threading import RLock
from uuid import uuid4

from rubbleloop.llm.conversation import ConversationContext


class SessionError(RuntimeError):
    """Base exception for session management."""


class SessionNotFoundError(SessionError):
    """Requested session does not exist."""


class SessionLimitError(SessionError):
    """Maximum session capacity has been reached."""


@dataclass
class AssistantSession:
    """An isolated assistant conversation session."""

    session_id: str
    context: ConversationContext

    lock: asyncio.Lock = field(
        default_factory=asyncio.Lock,
        repr=False,
        compare=False,
    )


class SessionManager:
    """Manage bounded, isolated conversation sessions."""

    def __init__(
        self,
        max_sessions: int = 100,
        max_turns: int = 10,
    ):
        if type(max_sessions) is not int or max_sessions < 1:
            raise ValueError(
                "max_sessions must be a positive integer."
            )

        if type(max_turns) is not int or max_turns < 1:
            raise ValueError(
                "max_turns must be a positive integer."
            )

        self.max_sessions = max_sessions
        self.max_turns = max_turns

        self._sessions: dict[str, AssistantSession] = {}
        self._lock = RLock()

    @property
    def session_count(self) -> int:
        """Return the number of stored sessions."""

        with self._lock:
            return len(self._sessions)

    def create_session(self) -> AssistantSession:
        """Create a new isolated conversation session."""

        with self._lock:
            if len(self._sessions) >= self.max_sessions:
                raise SessionLimitError(
                    "Maximum session capacity reached."
                )

            session_id = uuid4().hex

            while session_id in self._sessions:
                session_id = uuid4().hex

            session = AssistantSession(
                session_id=session_id,
                context=ConversationContext(
                    max_turns=self.max_turns,
                ),
            )

            self._sessions[session_id] = session

            return session

    def get_session(
        self,
        session_id: str,
    ) -> AssistantSession:
        """Retrieve an existing conversation session."""

        if (
            not isinstance(session_id, str)
            or not session_id.strip()
        ):
            raise SessionNotFoundError(
                "Invalid session identifier."
            )

        with self._lock:
            session = self._sessions.get(session_id)

            if session is None:
                raise SessionNotFoundError(
                    "Conversation session not found."
                )

            return session

    def get_or_create(
        self,
        session_id: str | None = None,
    ) -> AssistantSession:
        """Create a session or retrieve an existing one."""

        if session_id is None:
            return self.create_session()

        return self.get_session(session_id)


    async def reset_session(
        self,
        session_id: str,
    ) -> None:
        """Clear conversation history while retaining its ID."""

        session = self.get_session(session_id)

        async with session.lock:
            with self._lock:
                if self._sessions.get(session_id) is not session:
                    raise SessionNotFoundError(
                        "Conversation session not found."
                    )

                session.context.clear()

    async def delete_session(
        self,
        session_id: str,
    ) -> None:
        """Remove an existing conversation session."""

        session = self.get_session(session_id)

        async with session.lock:
            with self._lock:
                if self._sessions.get(session_id) is not session:
                    raise SessionNotFoundError(
                        "Conversation session not found."
                    )

                del self._sessions[session_id]
                session.context.clear()
