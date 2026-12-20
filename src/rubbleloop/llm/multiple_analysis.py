"""Individual analysis results and evidence provenance."""

import re
from math import fsum, isfinite
from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Any, Literal
from rubbleloop.llm.error_handling import detect_language
from rubbleloop.llm.geographic_guard import explicitly_strip_wide
from rubbleloop.llm.provider import ToolCall, ToolResult
from rubbleloop.llm.response_validation import (
    NON_ANALYTICAL_TOOLS,
    is_analytical_evidence,
)
from rubbleloop.llm.spatial_routing import (
    INTENT_TO_TOOLS,
    detect_spatial_intents,
    get_analysis_intents,
    is_facility_debris_proximity_request,
    needs_strip_road_comparison,
    is_factory_siting_request,
    requires_spatial_data,
)
from rubbleloop.llm.geographic_provenance import (
    AREA_CODE_TOOLS,
    LOCALITY_CODE_TOOLS,
    VALID_AREA_TYPES,
)

@dataclass(frozen=True)
class AnalysisArea:
    """Geographic scope associated with an analysis call."""

    area_type: str
    area_code: str

AnalysisStatus = Literal[
    "available",
    "unavailable",
    "failed",
]

@dataclass(frozen=True)
class AnalysisResult:
    """Preserve an individual MCP analysis execution."""

    analysis_id: str
    tool_name: str
    arguments: dict[str, Any]
    status: AnalysisStatus
    result: dict[str, Any] | None = None
    area: AnalysisArea | None = None

def classify_analysis_status(
    result: ToolResult,
) -> AnalysisStatus:
    """Determine the availability of an analysis result."""

    if result.is_error:
        return "failed"

    if not is_analytical_evidence(result):
        return "unavailable"

    return "available"

def extract_analysis_area(
    call: ToolCall,
) -> AnalysisArea | None:
    """Extract an explicit geographic scope from tool arguments."""

    if call.name in AREA_CODE_TOOLS:
        area_type = call.arguments.get("area_type")
        area_code = call.arguments.get("area_code")

    elif call.name in LOCALITY_CODE_TOOLS:
        area_type = "locality"
        area_code = call.arguments.get("locality_code")

    else:
        return None

    if (
        not isinstance(area_type, str)
        or area_type not in VALID_AREA_TYPES
        or not isinstance(area_code, str)
        or not area_code.strip()
    ):
        return None

    return AnalysisArea(
        area_type=area_type,
        area_code=area_code,
    )

def collect_analysis_results(
    tool_calls: tuple[ToolCall, ...],
    tool_results: tuple[ToolResult, ...],
) -> tuple[AnalysisResult, ...]:
    """Collect individual analyses while preserving provenance."""

    if len(tool_calls) != len(tool_results):
        raise ValueError(
            "Tool calls and results must have matching lengths."
        )

    analyses: list[AnalysisResult] = []

    for call, result in zip(
        tool_calls,
        tool_results,
        strict=True,
    ):
        if call.name != result.name:
            raise ValueError(
                "Tool call and result names must match."
            )

        if call.call_id != result.call_id:
            raise ValueError(
                "Tool call and result identifiers must match."
            )

        if call.name in NON_ANALYTICAL_TOOLS:
            continue

        status = classify_analysis_status(result)

        analyses.append(
            AnalysisResult(
                analysis_id=f"analysis-{len(analyses) + 1}",
                tool_name=call.name,
                arguments=deepcopy(call.arguments),
                status=status,
                result=(
                    deepcopy(result.result)
                    if status == "available"
                    and isinstance(result.result, dict)
                    else None
                ),
                area=(AnalysisArea(*result.geographic_scope) if result.geographic_scope
                      else extract_analysis_area(call)),
            )
        )

    return tuple(analyses)

@dataclass(frozen=True)
class GeographicCoverage:
    """Coverage of explicitly required geographic areas."""

    required_areas: tuple[AnalysisArea, ...]
    covered_areas: tuple[AnalysisArea, ...]
    missing_areas: tuple[AnalysisArea, ...]

    @property
    def is_complete(self) -> bool:
        return (
            bool(self.required_areas)
            and not self.missing_areas
        )


def evaluate_geographic_coverage(
    analyses: tuple[AnalysisResult, ...],
    required_areas: tuple[AnalysisArea, ...],
    *,
    tool_names: frozenset[str],
) -> GeographicCoverage:
    """Evaluate geographic coverage for relevant analyses."""

    required = tuple(dict.fromkeys(required_areas))

    available_areas = {
        analysis.area
        for analysis in analyses
        if analysis.status == "available"
        and analysis.area is not None
        and analysis.tool_name in tool_names
    }

    covered = tuple(
        area
        for area in required
        if area in available_areas
    )

    missing = tuple(
        area
        for area in required
        if area not in available_areas
    )

    return GeographicCoverage(
        required_areas=required,
        covered_areas=covered,
        missing_areas=missing,
    )

AnalysisCoverageStatus = Literal[
    "complete",
    "partial",
    "unavailable",
    "undetermined",
]

@dataclass(frozen=True)
class AnalysisRequirement:
    """An explicitly identified analysis requirement."""

    requirement_id: str
    tool_names: frozenset[str]
    area: AnalysisArea | None = None
    allowed_layers: frozenset[str] = frozenset()


@dataclass(frozen=True)
class AnalysisCoverage:
    """Coverage of identified analysis requirements."""

    status: AnalysisCoverageStatus
    covered_requirements: tuple[str, ...]
    missing_requirements: tuple[str, ...]


def matches_analysis_requirement(
    analysis: AnalysisResult,
    requirement: AnalysisRequirement,
) -> bool:
    """Check whether an analysis covers a requirement."""

    if analysis.status != "available":
        return False

    if analysis.tool_name not in requirement.tool_names:
        return False

    if (
        requirement.area is not None
        and analysis.area != requirement.area
    ):
        return False

    if (
        analysis.tool_name in {"get_features_by_area", "find_nearby_features"}
        and requirement.allowed_layers
    ):
        layer_field = {
            "get_features_by_area": "layer_name",
            "find_nearby_features": "target_layer",
        }.get(analysis.tool_name)
        layer_name = (
            analysis.arguments.get(layer_field)
            if layer_field is not None
            else None
        )

        if not isinstance(layer_name, str):
            return False

        if layer_name not in requirement.allowed_layers:
            return False

    return True

def evaluate_analysis_coverage(
    analyses: tuple[AnalysisResult, ...],
    requirements: tuple[AnalysisRequirement, ...],
) -> AnalysisCoverage:
    """Evaluate evidence against explicit requirements."""

    if not requirements:
        return AnalysisCoverage(
            status="undetermined",
            covered_requirements=(),
            missing_requirements=(),
        )

    requirement_ids = [
        requirement.requirement_id
        for requirement in requirements
    ]

    if len(requirement_ids) != len(set(requirement_ids)):
        raise ValueError(
            "Analysis requirement identifiers must be unique."
        )

    covered: list[str] = []
    missing: list[str] = []

    for requirement in requirements:
        matched = any(
          matches_analysis_requirement(
                analysis,
                requirement,
            )
            for analysis in analyses
        )
        if matched:
            covered.append(requirement.requirement_id)
        else:
            missing.append(requirement.requirement_id)

    if not missing:
        status = "complete"
    elif covered:
        status = "partial"
    else:
        status = "unavailable"

    return AnalysisCoverage(
        status=status,
        covered_requirements=tuple(covered),
        missing_requirements=tuple(missing),
    )

INTENT_ALLOWED_LAYERS = {
    "buildings": frozenset({
        "unosat_buildings_gaza",
    }),
    "roads": frozenset({
        "unosat_roads_gaza",
    }),
    "facilities": frozenset({
        "critical_facility_points_gaza",
        "critical_facility_polygons_gaza",
    }),
    "residential": frozenset({
        "residential_areas_gaza",
    }),
}

def build_analysis_requirements(
    question: str,
) -> tuple[AnalysisRequirement, ...]:
    """Build conservative requirements for recognized analyses."""

    if not requires_spatial_data(question):
        return ()

    requirements: list[AnalysisRequirement] = []
    if is_factory_siting_request(question):
        requirements.append(
            AnalysisRequirement(
                requirement_id="factory_siting",
                tool_names=frozenset(),
            )
        )

    intents = get_analysis_intents(question)

    # A debris hotspot is a single DBSCAN result. Keep independent requests
    # such as "total debris and hotspots" separate.
    if "clusters" in intents:
        remaining = re.sub(
            r"\b(?:debris|rubble)\s+(?:hotspots?|clusters?)\b|(?:تجمعات|بؤر|عناقيد) الركام",
            "", question, flags=re.IGNORECASE,
        )
        if "debris" not in detect_spatial_intents(remaining):
            intents = intents - {"debris"}

    # Compound spatial intents require specialized handling.
    # Do not incorrectly treat their components as independent
    # analysis requirements.
    if needs_strip_road_comparison(question):
        return (
            AnalysisRequirement("road_proximity", frozenset({"find_nearby_features"}),
                                allowed_layers=INTENT_ALLOWED_LAYERS["roads"]),
            AnalysisRequirement("road_assessment", frozenset({"get_road_damage"})),
        )
    if "proximity" in intents:
        if (
            "clusters" not in intents
            and is_facility_debris_proximity_request(question)
        ):
            return (
                AnalysisRequirement(
                    requirement_id="facility_proximity",
                    tool_names=frozenset({"find_nearby_features"}),
                    allowed_layers=INTENT_ALLOWED_LAYERS["facilities"],
                ),
            )
        return tuple(requirements)

    for intent in sorted(intents):
        if intent == "geography":
            continue

        tool_names = frozenset(
            INTENT_TO_TOOLS.get(intent, ())
        ) - NON_ANALYTICAL_TOOLS

        if not tool_names:
            continue

        requirements.append(
            AnalysisRequirement(
                requirement_id=intent,
                tool_names=tool_names,
                allowed_layers=INTENT_ALLOWED_LAYERS.get(
                    intent,
                    frozenset(),
                ),
            )
        )
    return tuple(requirements)

def apply_partial_analysis_notice(
    question: str,
    answer: str,
    coverage: AnalysisCoverage,
) -> str:
    """Communicate incomplete analysis coverage."""

    if coverage.status != "partial":
        return answer

    if detect_language(question) == "ar":
        notice = (
            "ملاحظة: لم يتم الحصول على جميع نتائج "
            "التحليلات المطلوبة. النتائج المتاحة "
            "تغطي جزءًا من الطلب فقط."
        )
    else:
        notice = (
            "Note: Not all requested analysis results "
            "were obtained. The available results "
            "cover only part of the request."
        )

    return f"{answer.rstrip()}\n\n{notice}"

def scope_analysis_requirements(
    requirements: tuple[AnalysisRequirement, ...],
    required_areas: tuple[AnalysisArea, ...],
    *,
    question: str = "",
) -> tuple[AnalysisRequirement, ...]:
    """Scope current-turn measurements without guessing mixed-area intent."""

    if any(
        requirement.requirement_id == "factory_siting"
        for requirement in requirements
    ):
        return requirements

    areas = tuple(dict.fromkeys(required_areas))

    # A supporting Gaza lookup is not a request for a city/governorate total.
    if len(areas) == 1 and explicitly_strip_wide(question):
        return requirements

    if question and len(areas) == 1:
        return tuple(
            replace(req, area=areas[0])
            if req.area is None and req.requirement_id in {"debris", "population"}
            else req
            for req in requirements
        )

    # Explicit shared scope: each measurement is required in each place.
    if (
        len(areas) > 1
        and {req.requirement_id for req in requirements} == {"debris", "population"}
        and re.search(r"\b(?:in|for) (?:both|each of)\b|في كل من", question, re.I)
    ):
        return tuple(
            scoped
            for req in requirements
            for scoped in scope_analysis_requirements((req,), areas)
        )

    if len(requirements) != 1 or len(areas) < 2:
        return requirements

    requirement = requirements[0]

    if requirement.area is not None:
        return requirements

    return tuple(
        AnalysisRequirement(
            requirement_id=(
                f"{requirement.requirement_id}:"
                f"{area.area_type}:"
                f"{area.area_code}"
            ),
            tool_names=requirement.tool_names,
            area=area,
            allowed_layers=requirement.allowed_layers,
        )
        for area in areas
    )


def strip_exposure_summary(question: str, analyses: tuple[AnalysisResult, ...]) -> str | None:
    """Compute both population methods over exactly the same returned zones."""
    if detect_language(question) != "en" or not explicitly_strip_wide(question):
        return None
    data = {a.tool_name: a.result for a in analyses}
    required = {"get_debris_statistics", "get_building_damage", "get_population_exposure"}
    if (len(data) != len(analyses) or not required <= data.keys()
            or data.keys() - required - {"get_residential_exposure"}
            or any(a.status != "available" or a.area or not a.result for a in analyses)):
        return None
    debris = data["get_debris_statistics"]
    buildings = data["get_building_damage"]
    population = data["get_population_exposure"]
    residential = data.get("get_residential_exposure")
    rows = population.get("results")
    if (buildings.get("area_name") or population.get("osm_id")
            or not isinstance(rows, list) or not rows or len(rows) != population.get("returned_areas")):
        return None

    def numeric(value):
        return type(value) in (float, int) and isfinite(value) and value >= 0

    total = debris.get("total_known_debris_tonnes")
    mean = debris.get("mean_debris_tonnes")
    sites = buildings.get("selected_feature_count")
    if not all(map(numeric, (total, mean, sites))):
        return None
    methods = ("estimated_population", "all_touched_estimated_population")
    if any(not isinstance(row, dict) or not numeric(row.get(key)) for row in rows for key in methods):
        return None
    center, touched = (fsum(row[key] for row in rows) for key in methods)
    sections = [
        f"**Gaza Strip debris (UNEP)**\n\n{total:,.2f} metric tonnes in known cells, "
        f"averaging {mean:,.2f} tonnes per known cell. Missing estimates are excluded.",
        f"**Building damage (UNOSAT)**\n\n{sites:,} recorded assessment sites. "
        "This count does not establish the percentage of all buildings damaged.",
    ]
    metadata = buildings.get("spatial_metadata")
    if isinstance(metadata, dict):
        sections.extend(note for note in (metadata.get("limitations") or [])
                        if isinstance(note, str) and "subset" in note.lower())
    if residential:
        areas = residential.get("results")
        if (residential.get("osm_id") or not isinstance(areas, list) or not areas
                or any(not isinstance(r, dict) or not numeric(r.get("exposed_site_count")) for r in areas)):
            return None
        peak = max(r["exposed_site_count"] for r in areas)
        sections.append(
            f"**Residential building exposure (OSM and UNOSAT)**\n\nAcross {len(areas)} returned "
            f"zones the largest count was {peak:,} assessment sites in one zone. "
            "This measures recorded building exposure, not proximity to debris."
        )
    sections.append(
        f"**Residential population (WorldPop and OSM)**\n\nAcross the {len(rows)} returned mapped "
        f"zones, pixel-center estimates sum to {center:,.2f} people. Including every touched "
        f"pixel gives an alternative all-touched estimate of {touched:,.2f} people. "
        "Do not add these methods together. Zones can overlap. These modeled sums do not "
        "represent the entire Gaza population or current observed counts."
    )
    return "\n\n".join(sections)
