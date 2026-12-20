
"""Verified geographic context for assistant conversations."""

from dataclasses import dataclass
from typing import Literal

from rubbleloop.llm.provider import ToolCall, ToolResult


GeographicStatus = Literal[
    "none",
    "resolved",
    "multiple",
    "ambiguous",
    "not_found",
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

        return self.status in {"ambiguous", "unresolved"}


def update_geographic_context(
    previous: GeographicContext,
    tool_results: tuple[ToolResult, ...],
    *,
    tool_calls: tuple[ToolCall, ...] = (),
) -> GeographicContext:
    """Update geographic context using current-turn MCP results."""

    if tool_calls:
        if len(tool_calls) != len(tool_results):
            raise ValueError(
                "Tool calls and results must have matching lengths."
            )
        resolution_results = effective_resolution_results(
            tool_calls,
            tool_results,
        )
    else:
        resolution_results = tuple(
            result
            for result in tool_results
            if result.name == "resolve_location"
        )

    if not resolution_results:
        return previous

    areas: list[GeographicArea] = []
    ambiguous = False
    not_found = False
    unresolved = False

    for result in resolution_results:
        if result.is_error:
            unresolved = True
            continue

        payload = result.result

        if not isinstance(payload, dict):
            unresolved = True
            continue

        status = payload.get("status")

        if status == "ambiguous":
            ambiguous = True
            continue

        if status == "not_found":
            not_found = True
            continue

        if status != "resolved":
            unresolved = True
            continue

        matches = payload.get("matches")

        if not isinstance(matches, list) or len(matches) != 1:
            unresolved = True
            continue

        match = matches[0]

        if not isinstance(match, dict):
            unresolved = True
            continue

        area_type = match.get("area_type")
        area_code = match.get("area_code")

        if (
            not isinstance(area_type, str)
            or area_type not in VALID_AREA_TYPES
            or not isinstance(area_code, str)
            or not area_code.strip()
        ):
            unresolved = True
            continue

        area = GeographicArea(
            area_type=area_type,
            area_code=area_code,
        )

        if area not in areas:
            areas.append(area)

    if unresolved:
        return GeographicContext(
            status="unresolved",
            areas=tuple(areas),
        )

    if ambiguous:
        return GeographicContext(
            status="ambiguous",
            areas=tuple(areas),
        )

    if not_found:
        return GeographicContext(
            status="not_found",
            areas=tuple(areas),
        )

    return GeographicContext(
        status="resolved" if len(areas) == 1 else "multiple",
        areas=tuple(areas),
    )


def effective_resolution_results(
    tool_calls: tuple[ToolCall, ...],
    tool_results: tuple[ToolResult, ...],
) -> tuple[ToolResult, ...]:
    """Keep the latest resolution outcome for each queried place."""

    if len(tool_calls) != len(tool_results):
        raise ValueError(
            "Tool calls and results must have matching lengths."
        )

    latest: dict[tuple[str, str], ToolResult] = {}
    for index, (call, result) in enumerate(
        zip(tool_calls, tool_results, strict=True)
    ):
        if call.name != "resolve_location" or result.name != "resolve_location":
            continue

        name = call.arguments.get("name")
        if not isinstance(name, str) or not name.strip():
            name = (
                result.result.get("query")
                if isinstance(result.result, dict)
                and isinstance(result.result.get("query"), str)
                else f"unidentified-{index}"
            )

        area_type = call.arguments.get("area_type")
        scope = area_type if isinstance(area_type, str) else ""
        key = (" ".join(name.casefold().split()), scope)
        # An exact resolution of an offered candidate completes that ambiguity,
        # even when the provider changes the query from a name to its code.
        if (not result.is_error and isinstance(result.result, dict)
                and result.result.get("status") == "resolved"
                and len(result.result.get("matches", [])) == 1):
            match = result.result["matches"][0]
            selected = (match.get("area_type"), match.get("area_code"))
            superseded = [
                old_key for old_key, old in latest.items()
                if not old.is_error and isinstance(old.result, dict)
                and old.result.get("status") == "ambiguous"
                and any((candidate.get("area_type"), candidate.get("area_code")) == selected
                        for candidate in old.result.get("matches", []) if isinstance(candidate, dict))
            ]
            for old_key in superseded:
                del latest[old_key]
        latest[key] = result

    return tuple(latest.values())

def clarified_candidate(question, context):
    """Match a unique offered code or parent name stated in a clarification."""
    import re

    if context is None or not context.geographic_context.requires_clarification or context.latest_turn is None:
        return None

    def words(text):
        return " ".join(re.findall(r"\w+", text.casefold()))

    query = " " + words(question) + " "
    matches = {}
    for result in context.latest_turn.tool_results:
        if result.name != "resolve_location" or result.is_error:
            continue
        for candidate in result.result.get("matches", []):
            code = candidate.get("area_code")
            kind = candidate.get("area_type")
            labels = [code, candidate.get("governorate_name")]
            if (kind in VALID_AREA_TYPES and isinstance(code, str)
                    and any(isinstance(label, str) and words(label)
                            and " " + words(label) + " " in query for label in labels)):
                matches[(kind, code)] = candidate
    return next(iter(matches.values())) if len(matches) == 1 else None
