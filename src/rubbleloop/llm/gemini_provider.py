
"""Google Gemini provider for RubbleLoop."""

from google import genai
from google.genai import types

from rubbleloop.llm.config import LLMConfig
from rubbleloop.llm.gemini_tools import build_gemini_tools
from rubbleloop.llm.provider import (
    LLMProvider,
    LLMResponse,
    LLMToolResponse,
    ToolCall,
    ToolDefinition,
)


class GeminiProvider(LLMProvider):
    """Google Gemini implementation."""

    def __init__(self, config: LLMConfig):
        self.config = config
        self.client = genai.Client(
            api_key=config.api_key
        )

    def generate(
        self,
        prompt: str,
        *,
        system_instruction: str | None = None,
    ) -> LLMResponse:
        """Generate a standard text response."""

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(
                "Prompt must be a non-empty string."
            )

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

    def generate_with_tools(
        self,
        contents: list[types.Content],
        tools: list[ToolDefinition],
        *,
        system_instruction: str | None = None,
    ) -> tuple[LLMToolResponse, types.Content]:
        """Generate text or native function calls."""

        if not contents:
            raise ValueError(
                "Conversation contents must not be empty."
            )

        generation_config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.2,
            tools=build_gemini_tools(tools),
            automatic_function_calling=(
                types.AutomaticFunctionCallingConfig(
                    disable=True,
                )
            ),
        )

        response = self.client.models.generate_content(
            model=self.config.model,
            contents=contents,
            config=generation_config,
        )

        if not response.candidates:
            raise RuntimeError(
                "Gemini returned no response candidates."
            )

        content = response.candidates[0].content

        if content is None or not content.parts:
            raise RuntimeError(
                "Gemini returned empty content."
            )

        tool_calls = []
        text_parts = []

        for part in content.parts:
            if part.function_call is not None:
                function_call = part.function_call

                if not function_call.name:
                    raise RuntimeError(
                        "Gemini returned an unnamed function call."
                    )

                tool_calls.append(
                    ToolCall(
                        name=function_call.name,
                        arguments=dict(
                            function_call.args or {}
                        ),
                        call_id=function_call.id,
                    )
                )

            elif part.text and not part.thought:
                text_parts.append(part.text)

        text = "\n".join(text_parts).strip()

        if not text and not tool_calls:
            raise RuntimeError(
                "Gemini returned neither text nor tool calls."
            )

        return (
            LLMToolResponse(
                model=self.config.model,
                provider=self.config.provider,
                text=text,
                tool_calls=tuple(tool_calls),
            ),
            content,
        )
