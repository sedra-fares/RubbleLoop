
"""Public request and response contracts for the assistant service."""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)
from rubbleloop.mcp_server.schemas import (
    SpatialAreaReference,
    SpatialMetric,
    SpatialFeatureReference,
)


class AssistantSchema(BaseModel):
    """Base configuration for public assistant schemas."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )


class AssistantRequest(AssistantSchema):
    """A question submitted to the RubbleLoop assistant."""

    question: str = Field(
        min_length=1,
        max_length=4000,
        description="Question in Arabic or English.",
    )

    session_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        description=(
            "Existing conversation session identifier. "
            "Omit to create a new session."
        ),
    )

    @field_validator("question", "session_id", mode="before")
    @classmethod
    def normalize_text(cls, value):
        if isinstance(value, str):
            return value.strip()

        return value


class AssistantValidationResponse(AssistantSchema):
    """Public response validation metadata."""

    is_valid: bool
    has_evidence: bool
    requires_clarification: bool

    warnings: list[str] = Field(default_factory=list)


AssistantErrorCode = Literal[
    "invalid_question",
    "invalid_session",
    "session_limit",
    "rate_limit",
    "timeout",
    "service_unavailable",
    "processing_limit",
    "configuration_error",
    "internal_error",
]


class AssistantErrorResponse(AssistantSchema):
    """Structured error returned to the backend."""

    code: AssistantErrorCode
    message: str = Field(min_length=1)
    retryable: bool

class AssistantVisualization(AssistantSchema):
    """Structured visualization data derived from MCP results."""

    areas: list[SpatialAreaReference] = Field(
        default_factory=list
    )

    layers: list[SpatialFeatureReference] = Field(
        default_factory=list
    )

    metrics: list[SpatialMetric] = Field(
        default_factory=list
    )

    limitations: list[str] = Field(
        default_factory=list
    )

class AssistantResponse(AssistantSchema):
    """Public result of an assistant request."""

    success: bool

    session_id: str | None = None

    answer: str | None = None

    model: str | None = None

    provider: str | None = None

    tools_used: list[str] = Field(default_factory=list)

    rounds: int = Field(default=0, ge=0)

    validation: AssistantValidationResponse | None = None

    error: AssistantErrorResponse | None = None

    visualization: AssistantVisualization | None = None

    @model_validator(mode="after")
    def validate_response_state(self):
        if self.success:
            if self.error is not None:
                raise ValueError(
                    "Successful responses cannot contain an error."
                )

            if not self.answer or not self.answer.strip():
                raise ValueError(
                    "Successful responses require an answer."
                )

            if not self.session_id or not self.session_id.strip():
                raise ValueError(
                    "Successful responses require a session ID."
                )

            if not self.model or not self.model.strip():
                raise ValueError(
                    "Successful responses require a model."
                )

            if not self.provider or not self.provider.strip():
                raise ValueError(
                    "Successful responses require a provider."
                )

            if self.validation is None:
                raise ValueError(
                    "Successful responses require validation metadata."
                )

            if not self.validation.is_valid:
                raise ValueError(
                    "Successful responses must be valid."
                )

            if self.rounds < 1:
                raise ValueError(
                    "Successful responses require at least one round."
                )

        else:
            if self.error is None:
                raise ValueError(
                    "Failed responses require error details."
                )

            if self.answer is not None:
                raise ValueError(
                    "Failed responses cannot contain an answer."
                )
        if self.visualization is not None:
          if not self.success:
           raise ValueError(
            "Failed responses cannot contain visualization."
        )

          if (
        self.validation is None
        or not self.validation.has_evidence
        or self.validation.requires_clarification
    ):
           raise ValueError(
            "Visualization requires validated evidence "
            "without unresolved clarification."
        )
        return self
