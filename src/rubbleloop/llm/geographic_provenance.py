
"""Geographic-code provenance validation for RubbleLoop."""

from rubbleloop.llm.provider import ToolCall, ToolResult
from rubbleloop.llm.tool_validation import ToolValidationError
from rubbleloop.llm.geographic_context import GeographicContext

AREA_CODE_TOOLS = frozenset({
    "get_debris_by_area",
    "get_features_by_area",
    "get_area_relationships",
    "get_area_geometry",
})

LOCALITY_CODE_TOOLS = frozenset({
    "get_locality_population",
    "get_locality_priority_comparison",
})

VALID_AREA_TYPES = frozenset({
    "governorate",
    "locality",
    "neighborhood",
})


class GeographicProvenance:
    """Track geographic identifiers verified by MCP resolution."""

    def __init__(self):
        self._verified_areas: set[tuple[str, str]] = set()

    @property
    def verified_areas(self) -> frozenset[tuple[str, str]]:
        """Return verified geographic identifiers."""

        return frozenset(self._verified_areas)

    def register_context(
        self,
        context: GeographicContext,
    ) -> None:
        """Restore verified identifiers from geographic context."""

        if context.status not in ("resolved", "multiple"):
            return

        for area in context.areas:
            if (
                area.area_type in VALID_AREA_TYPES
                and isinstance(area.area_code, str)
                and area.area_code.strip()
            ):
                self._verified_areas.add(
                    (area.area_type, area.area_code)
                )

    def register_result(self, result: ToolResult) -> None:
        """Register identifiers from successful resolution."""

        if result.is_error:
            return

        if result.name != "resolve_location":
            return

        payload = result.result

        if not isinstance(payload, dict):
            return

        if payload.get("status") != "resolved":
            return

        matches = payload.get("matches")

        if not isinstance(matches, list) or len(matches) != 1:
            return

        match = matches[0]

        if not isinstance(match, dict):
            return

        area_type = match.get("area_type")
        area_code = match.get("area_code")

        if (
            isinstance(area_type, str)
            and area_type in VALID_AREA_TYPES
            and isinstance(area_code, str)
            and area_code.strip()
        ):
            self._verified_areas.add(
                (area_type, area_code)
            )

    def is_verified(
        self,
        area_type: str,
        area_code: str,
    ) -> bool:
        """Check whether an identifier has been resolved."""

        return (
            area_type,
            area_code,
        ) in self._verified_areas

    def validate_call(self, call: ToolCall) -> None:
        """Reject unresolved geographic identifiers."""

        if call.name in AREA_CODE_TOOLS:
            area_type = call.arguments.get("area_type")
            area_code = call.arguments.get("area_code")

        elif call.name in LOCALITY_CODE_TOOLS:
            area_type = "locality"
            area_code = call.arguments.get("locality_code")

        else:
            return

        # Ranking and aggregate tools may omit an area code.
        # Required arguments are checked by schema validation.
        if area_code is None:
            return

        if (
            not isinstance(area_type, str)
            or area_type not in VALID_AREA_TYPES
            or not isinstance(area_code, str)
            or not area_code.strip()
        ):
            raise ToolValidationError(
                "Invalid geographic identifier."
            )

        if not self.is_verified(area_type, area_code):
            raise ToolValidationError(
                f"Geographic identifier '{area_code}' "
                f"for area type '{area_type}' has not "
                "been verified. Use resolve_location "
                "before executing this tool."
            )
    def validate_context_call(
        self,
        call: ToolCall,
        context: GeographicContext,
    ) -> None:
        """Prevent unsupported reuse of historical geographic areas."""

        if call.name in AREA_CODE_TOOLS:
            area_type = call.arguments.get("area_type")
            area_code = call.arguments.get("area_code")

        elif call.name in LOCALITY_CODE_TOOLS:
            area_type = "locality"
            area_code = call.arguments.get("locality_code")

        else:
            return

        if area_code is None:
            return

        if context.requires_clarification:
            raise ToolValidationError(
                "Geographic context is unresolved. "
                "Use resolve_location before executing "
                "area-specific analysis."
            )

        if context.status in ("resolved", "multiple"):
            allowed_areas = {
                (area.area_type, area.area_code)
                for area in context.areas
            }

            if (area_type, area_code) not in allowed_areas:
                raise ToolValidationError(
                    "The requested geographic identifier "
                    "does not belong to the current geographic "
                    "context. Use resolve_location first."
                )
            
    def clear(self) -> None:
        """Remove all verified geographic identifiers."""

        self._verified_areas.clear()