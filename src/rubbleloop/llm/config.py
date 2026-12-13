
"""Configuration management for the RubbleLoop LLM assistant."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class LLMConfig:
    """Validated configuration for the LLM provider."""

    api_key: str = field(repr=False)
    model: str = "gemini-3.1-flash-lite"
    provider: str = "gemini"

    def __post_init__(self) -> None:
        if not self.api_key.strip():
            raise ValueError("Gemini API key must not be empty.")

        if not self.model.strip():
            raise ValueError("Gemini model must not be empty.")

        if self.provider != "gemini":
            raise ValueError("Unsupported LLM provider.")


def load_llm_config(
    repository_root: str | Path = PROJECT_ROOT,
) -> LLMConfig:
    """Load LLM settings from environment variables."""

    root = Path(repository_root).resolve()

    load_dotenv(
        dotenv_path=root / ".env",
        override=False,
    )

    return LLMConfig(
        api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        model=os.getenv(
            "GEMINI_MODEL",
            "gemini-3.1-flash-lite",
        ).strip(),
        provider=os.getenv(
            "LLM_PROVIDER",
            "gemini",
        ).strip().lower(),
    )
