
"""Verified geographic context for assistant conversations."""

from dataclasses import dataclass
from typing import Literal

from rubbleloop.llm.provider import ToolResult


GeographicStatus = Literal[
    "none",
    "resolved",
    "multiple",
    "unresolved",
]

VALID_AREA_TYPES = frozenset({
    "governorate",
    "locality",
    "neighborhood",
})


@dataclass(frozen=True)
class GeographicArea:
    """A geographic area verified through MCP resolution."""

    area_type: str
    area_code: str


@dataclass(frozen=True)
class GeographicContext:
    """Current geographic state of a conversation."""

    status: GeographicStatus = "none"
    areas: tuple[GeographicArea, ...] = ()

    @property
    def active_area(self) -> GeographicArea | None:
        """Return the active area only when unambiguous."""

        if self.status == "resolved" and len(self.areas) == 1:
            return self.areas[0]

        return None

    @property
    def requires_clarification(self) -> bool:
        """Indicate whether geographic resolution is incomplete."""

        return self.status == "unresolved"


def update_geographic_context(
    previous: GeographicContext,
    tool_results: tuple[ToolResult, ...],
) -> GeographicContext:
    """Update geographic context using current-turn MCP results."""

    resolution_results = [
        result
        for result in tool_results
        if result.name == "resolve_location"
    ]

    if not resolution_results:
        return previous

    areas: list[GeographicArea] = []

    for result in resolution_results:
        if result.is_error:
            return GeographicContext(status="unresolved")

        payload = result.result

        if not isinstance(payload, dict):
            return GeographicContext(status="unresolved")

        if payload.get("status") != "resolved":
            return GeographicContext(status="unresolved")

        matches = payload.get("matches")

        if not isinstance(matches, list) or len(matches) != 1:
            return GeographicContext(status="unresolved")

        match = matches[0]

        if not isinstance(match, dict):
            return GeographicContext(status="unresolved")

        area_type = match.get("area_type")
        area_code = match.get("area_code")

        if (
            not isinstance(area_type, str)
            or area_type not in VALID_AREA_TYPES
            or not isinstance(area_code, str)
            or not area_code.strip()
        ):
            return GeographicContext(status="unresolved")

        area = GeographicArea(
            area_type=area_type,
            area_code=area_code,
        )

        if area not in areas:
            areas.append(area)

    return GeographicContext(
        status="resolved" if len(areas) == 1 else "multiple",
        areas=tuple(areas),
    )