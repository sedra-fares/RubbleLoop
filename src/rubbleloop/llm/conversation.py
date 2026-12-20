
"""Conversation context management for RubbleLoop."""

from dataclasses import dataclass
from copy import deepcopy

from rubbleloop.llm.provider import ToolCall, ToolResult
from rubbleloop.llm.geographic_context import (
    GeographicContext,
    update_geographic_context,
)

@dataclass(frozen=True)
class ConversationTurn:
    """A completed user and assistant interaction."""

    question: str
    answer: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_results: tuple[ToolResult, ...] = ()


class ConversationContext:
    """Maintain bounded conversation history."""

    def __init__(self, max_turns: int = 10):
        if type(max_turns) is not int or max_turns < 1:
            raise ValueError(
                "max_turns must be a positive integer."
            )

        self.max_turns = max_turns
        self._turns: list[ConversationTurn] = []
        self._geographic_context = GeographicContext()

    @property
    def geographic_context(self) -> GeographicContext:
     """Return the current verified geographic context."""

     return self._geographic_context
    @property
    def turns(self) -> tuple[ConversationTurn, ...]:
        """Return an independent copy of conversation history."""

        return tuple(deepcopy(self._turns))

    @property
    def turn_count(self) -> int:
        """Return the number of stored conversation turns."""

        return len(self._turns)

    @property
    def latest_turn(self) -> ConversationTurn | None:
        """Return the most recent completed interaction."""

        if not self._turns:
            return None

        return deepcopy(self._turns[-1])

    def add_turn(self, turn: ConversationTurn) -> None:
        """Store a completed interaction."""

        if not isinstance(turn, ConversationTurn):
            raise TypeError(
                "turn must be a ConversationTurn."
            )

        if (
            not isinstance(turn.question, str)
            or not turn.question.strip()
        ):
            raise ValueError(
                "Question must be a non-empty string."
            )

        if (
            not isinstance(turn.answer, str)
            or not turn.answer.strip()
        ):
            raise ValueError(
                "Answer must be a non-empty string."
            )

        self._turns.append(deepcopy(turn))
        self._geographic_context = update_geographic_context(
    previous=self._geographic_context,
    tool_results=turn.tool_results,
    tool_calls=turn.tool_calls,
)
        if len(self._turns) > self.max_turns:
            self._turns = self._turns[-self.max_turns:]

    def clear(self) -> None:
     """Clear conversation history and geographic context."""

     self._turns.clear()
     self._geographic_context = GeographicContext()