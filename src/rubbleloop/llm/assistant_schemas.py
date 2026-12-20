
"""Public request and response contracts for the assistant service."""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)
from rubbleloop.mcp_server.visualization import MapProfile, validate_profiles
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

    map_profiles: list[MapProfile] = Field(default_factory=list, exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def check_profiles(self):
        validate_profiles(self.map_profiles, self.areas, self.layers)
        return self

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

class AssistantAnalysis(AssistantSchema):
    """Public representation of an individual analysis."""

    analysis_id: str = Field(min_length=1)
    map_profiles: list[MapProfile] = Field(default_factory=list, exclude_if=lambda v: not v)

    tool_name: str = Field(min_length=1)

    status: Literal[
        "available",
        "unavailable",
        "failed",
    ]

    scope_label: str | None = None

    areas: list[SpatialAreaReference] = Field(
        default_factory=list
    )

    metrics: list[SpatialMetric] = Field(
        default_factory=list
    )

    records: list[
        dict[str, str | int | float | bool | None]
    ] = Field(default_factory=list)

    layers: list[SpatialFeatureReference] = Field(
        default_factory=list
    )

    limitations: list[str] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_analysis_state(self):
        validate_profiles(self.map_profiles, self.areas, self.layers)
        if self.status != "available":
            if self.metrics or self.records or self.layers or self.map_profiles:
                raise ValueError(
                    "Unavailable or failed analyses cannot "
                    "contain measurements, records, or visualization layers."
                )

        return self


class AssistantAnalysisCoverage(AssistantSchema):
    """Preliminary coverage of recognized analysis requirements."""

    status: Literal[
        "complete",
        "partial",
        "unavailable",
        "undetermined",
    ]

    covered_requirements: list[str] = Field(
        default_factory=list
    )

    missing_requirements: list[str] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_coverage_state(self):
        covered = set(self.covered_requirements)
        missing = set(self.missing_requirements)

        if len(covered) != len(self.covered_requirements):
            raise ValueError("Covered requirements must be unique.")
        if len(missing) != len(self.missing_requirements):
            raise ValueError("Missing requirements must be unique.")
        if covered & missing:
            raise ValueError("A requirement cannot be both covered and missing.")

        expected = {
            "complete": (True, False),
            "partial": (True, True),
            "unavailable": (False, True),
            "undetermined": (False, False),
        }
        if (bool(covered), bool(missing)) != expected[self.status]:
            raise ValueError("Coverage status does not match its requirements.")

        return self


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
    analyses: list[AssistantAnalysis] = Field(
        default_factory=list
    )

    analysis_coverage: AssistantAnalysisCoverage | None = None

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

        # Validate visualization only when it exists.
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

        # Validate multiple-analysis metadata.
        if self.analyses or self.analysis_coverage is not None:
            if not self.success:
                raise ValueError(
                    "Failed responses cannot contain "
                    "analysis metadata."
                )

            if (
                self.validation is None
                or self.validation.requires_clarification
            ):
                raise ValueError(
                    "Analysis metadata requires a response "
                    "without unresolved clarification."
                )

            if any(
                analysis.status == "available"
                for analysis in self.analyses
            ):
                if not self.validation.has_evidence:
                    raise ValueError(
                        "Available analyses require evidence."
                    )

        analysis_ids = [analysis.analysis_id for analysis in self.analyses]
        if len(analysis_ids) != len(set(analysis_ids)):
            raise ValueError("Analysis identifiers must be unique.")

        if (
            self.analysis_coverage is not None
            and self.analysis_coverage.status in ("complete", "partial")
            and (self.validation is None or not self.validation.has_evidence)
        ):
            raise ValueError("Complete or partial coverage requires evidence.")

        return self
