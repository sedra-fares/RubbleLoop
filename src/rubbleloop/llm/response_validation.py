
"""Validate assistant responses and supporting evidence."""

from dataclasses import dataclass
from typing import Any

from rubbleloop.llm.geographic_guard import (
    is_location_not_found,
    requires_geographic_clarification,
)
from rubbleloop.llm.provider import ToolResult
import math

@dataclass(frozen=True)
class ResponseValidation:
    is_valid: bool
    has_evidence: bool
    requires_clarification: bool
    warnings: tuple[str, ...] = ()

def contains_usable_value(value: Any) -> bool:
    """Check whether a payload contains meaningful data."""

    if value is None:
        return False

    if isinstance(value, bool):
        return True

    if isinstance(value, int):
        return True

    if isinstance(value, float):
        return math.isfinite(value)

    if isinstance(value, str):
        return bool(value.strip())

    if isinstance(value, dict):
        return any(
            contains_usable_value(item)
            for item in value.values()
        )

    if isinstance(value, (list, tuple)):
        return any(
            contains_usable_value(item)
            for item in value
        )

    return False

# Provenance, selectors and display hints cannot establish a measurement.
_DESCRIPTORS = frozenset({
    "metadata", "map_profiles", "truncated", "offset", "limit", "next_offset",
    "spatial_metadata", "source", "unit", "units", "limitations", "status",
    "area_code", "locality_code", "neighborhood_code", "governorate_code",
    "area_type", "layer", "layer_name", "crs", "method", "algorithm",
    "year", "data_type", "name_en", "name_ar", "name", "osm_id",
    "eps", "min_samples", "distance_m", "weights", "score_scale",
})


def _has_observation(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_has_observation(v) for k, v in value.items() if k not in _DESCRIPTORS)
    if isinstance(value, (list, tuple)):
        return any(_has_observation(v) for v in value)
    # Analytical wrappers return measurements or counts, including zero.
    # Descriptive strings alone cannot support a numerical answer.
    return not isinstance(value, str) and contains_usable_value(value)


def is_usable_evidence(result: ToolResult) -> bool:
    """Check whether a tool result provides usable evidence."""

    if result.is_error:
        return False

    payload = result.result

    if not isinstance(payload, dict) or not payload:
        return False

    if result.name == "health_check":
        return False

    if result.name == "resolve_location":
        return payload.get("status") == "resolved"

    if payload.get("error"):
        return False

    if payload.get("status") in (
        "error",
        "failed",
        "unavailable",
        "not_found",
    ):
        return False

    if result.name in NON_ANALYTICAL_TOOLS:
        return contains_usable_value(payload)
    if "results" in payload and not isinstance(payload["results"], list):
        return False
    return _has_observation(payload)

NON_ANALYTICAL_TOOLS = frozenset({
    "health_check",
    "resolve_location",
    "get_area_geometry",
    "get_area_relationships",
})


def is_analytical_evidence(result: ToolResult) -> bool:
    """Check whether a result can support analytical claims."""

    if result.name in NON_ANALYTICAL_TOOLS:
        return False

    return is_usable_evidence(result)

def validate_response(
    answer: str,
    tool_results: tuple[ToolResult, ...] = (),
    historical_evidence: list[dict[str, Any]] | None = None,
    geographic_results: tuple[ToolResult, ...] | None = None,
) -> ResponseValidation:
    """Check response structure and evidence availability."""

    warnings = []
    resolution_results = (
        tuple(
            result
            for result in tool_results
            if result.name == "resolve_location"
        )
        if geographic_results is None
        else geographic_results
    )

    if not isinstance(answer, str) or not answer.strip():
        return ResponseValidation(
            is_valid=False,
            has_evidence=False,
            requires_clarification=False,
            warnings=("Assistant response is empty.",),
        )

    requires_clarification = any(
        requires_geographic_clarification(result)
        for result in resolution_results
    )
    location_not_found = any(
        is_location_not_found(result)
        for result in resolution_results
    )

    current_evidence = any(
        is_usable_evidence(result)
        for result in tool_results
    )

    previous_evidence = any(
        is_usable_evidence(
            ToolResult(
                name=item["tool_name"],
                result=item["result"],
            )
        )
        for turn in (historical_evidence or [])
        for item in turn.get("tool_results", [])
    )

    if tool_results:
      has_evidence = current_evidence
    else:
      has_evidence = previous_evidence

    analytical_attempts = [
    result
    for result in tool_results
    if result.name not in NON_ANALYTICAL_TOOLS
]

    if analytical_attempts and not any(
     is_analytical_evidence(result)
     for result in analytical_attempts
):
     has_evidence = False

    if requires_clarification:
     has_evidence = False

    if requires_clarification:
        warnings.append(
            "Geographic clarification is required."
        )

    if location_not_found:
        warnings.append(
            "The requested geographic location was not found."
        )

    if any(result.is_error for result in tool_results):
        warnings.append(
            "One or more tool executions failed."
        )

    if (
        not has_evidence
        and not requires_clarification
        and not location_not_found
    ):
        warnings.append(
            "No supporting MCP evidence is available."
        )

    return ResponseValidation(
        is_valid=True,
        has_evidence=has_evidence,
        requires_clarification=requires_clarification,
        warnings=tuple(warnings),
    )
