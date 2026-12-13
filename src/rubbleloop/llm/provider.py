
"""Common interface for RubbleLoop LLM providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class LLMResponse:
    """Standard response returned by an LLM provider."""

    text: str
    model: str
    provider: str


class LLMProvider(ABC):
    """Abstract interface for language model providers."""

    @abstractmethod
    def generate(
        self,
        prompt: str,
        *,
        system_instruction: str | None = None,
    ) -> LLMResponse:
        """Generate a response from a user prompt."""
        raise NotImplementedError
