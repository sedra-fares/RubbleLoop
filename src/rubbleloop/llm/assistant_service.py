
"""Unified assistant service for backend API integration."""

from rubbleloop.llm.assistant_schemas import (
    AssistantErrorResponse,
    AssistantRequest,
    AssistantResponse,
    AssistantValidationResponse,
    AssistantAnalysis,
    AssistantAnalysisCoverage,
    AssistantVisualization,
)
from rubbleloop.mcp_server.schemas import SpatialAreaReference
from pydantic import ValidationError
from rubbleloop.llm.grounding import has_unavailable_analysis
from rubbleloop.llm.response_validation import is_usable_evidence
from rubbleloop.mcp_server.schemas import SpatialMetadata
from rubbleloop.mcp_server.visualization import LayerProfile
from rubbleloop.llm.orchestrator import AssistantResult
from rubbleloop.llm.config import load_llm_config
from rubbleloop.llm.error_handling import (
    build_assistant_error,
    classify_exception,
    detect_language,
)
from rubbleloop.llm.gemini_provider import GeminiProvider
from rubbleloop.llm.orchestrator import RubbleLoopOrchestrator
from rubbleloop.llm.safe_execution import safe_ask
from rubbleloop.llm.session_manager import (
    SessionLimitError,
    SessionManager,
    SessionNotFoundError,
)


class AssistantService:
    """Public service interface for the RubbleLoop assistant."""

    def __init__(
        self,
        assistant: RubbleLoopOrchestrator | None = None,
        session_manager: SessionManager | None = None,
    ):
        self.session_manager = (
            session_manager
            if session_manager is not None
            else SessionManager()
        )

        self._assistant = assistant
        self._initialization_error = None

        if self._assistant is None:
            try:
                config = load_llm_config()
                provider = GeminiProvider(config)

                self._assistant = RubbleLoopOrchestrator(
                    provider=provider,
                )

            except ValueError:
                self._initialization_error = (
                    "configuration_error"
                )

            except Exception as exc:
                self._initialization_error = (
                    classify_exception(exc)
                )

    @property
    def is_ready(self) -> bool:
        """Indicate whether local assistant initialization succeeded."""

        return (
            self._assistant is not None
            and self._initialization_error is None
        )

    async def ask(
        self,
        request: AssistantRequest,
    ) -> AssistantResponse:
        """Process a question within an isolated session."""

        if not isinstance(request, AssistantRequest):
            return self._error_response(
                code="invalid_question",
                message="Please provide a valid assistant request.",
                retryable=False,
            )

        language = detect_language(request.question)

        if not self.is_ready:
            error = build_assistant_error(
                self._initialization_error or "internal_error",
                request.question,
            )

            return self._error_response(
                code=error.code,
                message=error.message,
                retryable=error.retryable,
                session_id=request.session_id,
            )

        try:
            session = self.session_manager.get_or_create(
                request.session_id,
            )

        except SessionNotFoundError:
            return self._invalid_session_response(
                language=language,
                session_id=request.session_id,
            )

        except SessionLimitError:
            return self._error_response(
                code="session_limit",
                message=(
                    "تم الوصول إلى الحد الأقصى لجلسات المحادثة."
                    if language == "ar"
                    else "The conversation session limit has been reached."
                ),
                retryable=True,
            )

        async with session.lock:
            try:
                current_session = (
                    self.session_manager.get_session(
                        session.session_id,
                    )
                )

                if current_session is not session:
                    raise SessionNotFoundError()

            except SessionNotFoundError:
                return self._invalid_session_response(
                    language=language,
                    session_id=session.session_id,
                )

            try:
                outcome = await safe_ask(
                    self._assistant,
                    request.question,
                    context=session.context,
                )

                if not outcome.success:
                    if outcome.error is None:
                        raise RuntimeError(
                            "Missing assistant error details."
                        )

                    return self._error_response(
                        code=outcome.error.code,
                        message=outcome.error.message,
                        retryable=outcome.error.retryable,
                        session_id=session.session_id,
                    )

                result = outcome.result

                if result is None or result.validation is None:
                    raise RuntimeError(
                        "Missing assistant result or validation."
                    )

                if not result.validation.is_valid:
                    raise RuntimeError(
                        "Assistant response validation failed."
                    )

                tools_used = list(
                    dict.fromkeys(
                        call.name
                        for call, tool_result in zip(
                            result.tool_calls,
                            result.tool_results,
                            strict=True,
                        )
                        if not tool_result.is_error
                    )
                )

                return AssistantResponse(
                    success=True,
                    visualization=self._build_visualization(result),
                    analyses=self._build_analyses(result),
                    analysis_coverage=self._build_analysis_coverage(
                        result
                    ),
                    session_id=session.session_id,
                    answer=result.answer,
                    model=result.model,
                    provider=result.provider,
                    tools_used=tools_used,
                    rounds=result.rounds,
                    validation=AssistantValidationResponse(
                        is_valid=result.validation.is_valid,
                        has_evidence=result.validation.has_evidence,
                        requires_clarification=(
                            result.validation.requires_clarification
                        ),
                        warnings=list(
                            result.validation.warnings
                        ),
                    ),
                )

            except Exception as exc:
                error = build_assistant_error(
                    classify_exception(exc),
                    request.question,
                )

                return self._error_response(
                    code=error.code,
                    message=error.message,
                    retryable=error.retryable,
                    session_id=session.session_id,
                )

    @staticmethod
    def _build_analyses(
        result: AssistantResult,
    ) -> list[AssistantAnalysis]:
        """Convert internal analyses into public responses."""

        validation = result.validation

        if (
            validation is None
            or not validation.is_valid
            or validation.requires_clarification
        ):
            return []

        analyses = []

        for analysis in result.analyses:
            if (
                analysis.status == "available"
                and not validation.has_evidence
            ):
                continue

            areas = []
            metrics = []
            layers = []
            limitations = []
            profiles = []

            if analysis.area is not None:
                areas.append(
                    SpatialAreaReference(
                        area_type=analysis.area.area_type,
                        area_code=analysis.area.area_code,
                    )
                )

            if (
                analysis.status == "available"
                and isinstance(analysis.result, dict)
            ):
                raw_metadata = analysis.result.get(
                    "spatial_metadata"
                )

                if raw_metadata is not None:
                    try:
                        metadata = SpatialMetadata.model_validate(
                            raw_metadata
                        )
                    except ValidationError:
                        metadata = None

                    if metadata is not None:
                        for area in metadata.areas:
                            if not any(
                                existing.area_type == area.area_type
                                and existing.area_code == area.area_code
                                for existing in areas
                            ):
                                areas.append(area)

                        metrics = list(metadata.metrics)
                        layers = list(metadata.feature_refs)
                        profiles = metadata.map_profiles
                        limitations = list(metadata.limitations)

            analyses.append(
                AssistantAnalysis(
                    analysis_id=analysis.analysis_id,
                    map_profiles=profiles,
                    tool_name=analysis.tool_name,
                    status=analysis.status,
                    areas=areas,
                    metrics=metrics,
                    layers=layers,
                    limitations=limitations,
                )
            )

        return analyses


    @staticmethod
    def _build_analysis_coverage(
        result: AssistantResult,
    ) -> AssistantAnalysisCoverage | None:
        """Expose preliminary analysis coverage."""

        validation = result.validation
        coverage = result.analysis_coverage

        if (
            validation is None
            or not validation.is_valid
            or validation.requires_clarification
            or coverage is None
        ):
            return None

        if coverage.status == "undetermined":
            return None

        if (
            coverage.status in ("complete", "partial")
            and not validation.has_evidence
        ):
            return None

        return AssistantAnalysisCoverage(
            status=coverage.status,
            covered_requirements=list(
                coverage.covered_requirements
            ),
            missing_requirements=list(
                coverage.missing_requirements
            ),
        )

    @staticmethod
    def _build_visualization(
        result: AssistantResult,
    ) -> AssistantVisualization | None:
        """Extract validated spatial metadata from MCP results."""

        validation = result.validation

        if (
            validation is None
            or not validation.is_valid
            or not validation.has_evidence
            or validation.requires_clarification
            or has_unavailable_analysis(result.tool_results)
        ):
            return None

        areas = []
        layers = []
        metrics = []
        limitations = []
        profiles = {}

        for tool_result in result.tool_results:
            if not is_usable_evidence(tool_result):
                continue

            payload = tool_result.result

            if not isinstance(payload, dict):
                continue

            raw_metadata = payload.get("spatial_metadata")

            if raw_metadata is None:
                continue

            try:
                metadata = SpatialMetadata.model_validate(
                    raw_metadata
                )
            except ValidationError:
                continue

            for area in metadata.areas:
                if area not in areas:
                    areas.append(area)

            for layer in metadata.feature_refs:
                if layer not in layers:
                    layers.append(layer)

            for profile in metadata.map_profiles:
                index = None  # One shared profile covers all referenced areas.
                if isinstance(profile, LayerProfile):
                    ref = metadata.feature_refs[profile.layer_index]
                    index = layers.index(ref)
                    profile = profile.model_copy(update={"layer_index": index})
                    previous = profiles.get(index)
                    if previous is not None and previous.truncated != profile.truncated:
                        # The selection is identical but the original match counts differ.
                        profile = profile.model_copy(update={"truncated": None})
                profiles[index] = profile

            metrics.extend(metadata.metrics)

            for limitation in metadata.limitations:
                if limitation not in limitations:
                    limitations.append(limitation)

        if not (areas or layers or metrics or limitations):
            return None

        return AssistantVisualization(
            map_profiles=list(profiles.values()),
            areas=areas,
            layers=layers,
            metrics=metrics,
            limitations=limitations,
        )


    async def reset_session(
        self,
        session_id: str,
    ) -> None:
        """Clear an existing conversation."""

        await self.session_manager.reset_session(
            session_id,
        )

    async def delete_session(
        self,
        session_id: str,
    ) -> None:
        """Delete an existing conversation."""

        await self.session_manager.delete_session(
            session_id,
        )

    @staticmethod
    def _error_response(
        *,
        code,
        message: str,
        retryable: bool,
        session_id: str | None = None,
    ) -> AssistantResponse:
        """Build a structured public error response."""

        return AssistantResponse(
            success=False,
            session_id=session_id,
            error=AssistantErrorResponse(
                code=code,
                message=message,
                retryable=retryable,
            ),
        )

    @classmethod
    def _invalid_session_response(
        cls,
        *,
        language: str,
        session_id: str | None,
    ) -> AssistantResponse:
        """Build a localized session error."""

        return cls._error_response(
            code="invalid_session",
            message=(
                "جلسة المحادثة غير موجودة."
                if language == "ar"
                else "The conversation session does not exist."
            ),
            retryable=False,
            session_id=session_id,
        )
