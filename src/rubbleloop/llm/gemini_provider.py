
"""Google Gemini provider for the RubbleLoop LLM assistant."""

from google import genai
from google.genai import types

from rubbleloop.llm.config import LLMConfig
from rubbleloop.llm.provider import LLMProvider, LLMResponse


class GeminiProvider(LLMProvider):
    """Gemini implementation of the common LLM provider interface."""

    def __init__(self, config: LLMConfig) -> None:
        self.config = config
        self.client = genai.Client(
            api_key=config.api_key,
        )

    def generate(
        self,
        prompt: str,
        *,
        system_instruction: str | None = None,
    ) -> LLMResponse:
        """Generate a text response using the configured Gemini model."""

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt must be a non-empty string.")

        generation_config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.2,
        )

        response = self.client.models.generate_content(
            model=self.config.model,
            contents=prompt,
            config=generation_config,
        )

        if not response.text or not response.text.strip():
            raise RuntimeError(
                "Gemini returned an empty text response."
            )

        return LLMResponse(
            text=response.text.strip(),
            model=self.config.model,
            provider=self.config.provider,
        )
