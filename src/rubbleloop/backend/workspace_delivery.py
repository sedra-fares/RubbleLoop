"""Translate already-validated assistant references into API delivery instructions."""

from rubbleloop.backend.workspace_schemas import (
    DeliveryGroup, DeliveryInstruction, FeatureReferenceRequest, WorkspaceDelivery,
)
from pydantic import ValidationError
from rubbleloop.backend.workspace_sources import group_source_ids

# fid refers to the native processed GeoPackage index, not the original raw
# facility source_fid. feature_id is the canonical serialized feature ID.
RAW_FIELDS = {
    "gaza_boundary": {"adm1_pcode", "fid", "source_fid", "feature_id"},
    "osm_roads_gaza": {"osm_id", "fid", "source_fid", "feature_id"},
    "osm_buildings_gaza": {"osm_id", "fid", "source_fid", "feature_id"},
    "unosat_buildings_gaza": {"OBJECTID", "fid", "source_fid", "feature_id"},
    "unosat_roads_gaza": {"OBJECTID", "fid", "source_fid", "feature_id"},
    "unep_debris_gaza": {"fid", "source_fid", "source_id", "feature_id"},
    "residential_areas_gaza": {"osm_id", "fid", "source_fid", "feature_id"},
    "critical_facility_points_gaza": {"fid", "feature_id"},
    "critical_facility_polygons_gaza": {"fid", "feature_id"},
}

# Derived IDs are tied to analysis parameters (or fixed existing analysis).
DERIVED_FIELDS = {
    "residential_priority": ("osm_id", ()),
    "residential_population_exposure": ("osm_id", ()),
    "debris_hotspots": ("cluster_id", ("eps", "min_samples")),
    "debris_clusters": ("source_fid", ("eps", "min_samples")),
    "road_damage_proximity": ("OBJECTID", ("distance_m",)),
    "population_near_debris_exposure": ("feature_id", ("distance_m",)),
}


def reference_problem(request: FeatureReferenceRequest) -> str | None:
    supplied = {
        name for name in ("eps", "min_samples", "distance_m")
        if getattr(request, name) is not None
    }
    if request.layer_name in RAW_FIELDS:
        if request.id_field not in RAW_FIELDS[request.layer_name]:
            return "Unsupported identifier field for this source layer."
        if supplied:
            return "Analysis parameters are not accepted for a raw source layer."
        return None
    if request.layer_name in DERIVED_FIELDS:
        field, required = DERIVED_FIELDS[request.layer_name]
        if request.id_field != field:
            return "Unsupported identifier field for this derived layer."
        if supplied != set(required):
            return "The exact analysis parameters are required for derived geometry."
        return None
    return "Unregistered spatial result layer."


def _layer_instruction(index, ref):
    try:
        request = FeatureReferenceRequest(
            layer_name=ref.layer_name,
            id_field=ref.id_field,
            feature_ids=list(ref.feature_ids),
            eps=ref.eps,
            min_samples=ref.min_samples,
            distance_m=ref.distance_m,
        )
        reason = reference_problem(request)
    except ValidationError:
        reason = "Reference IDs exceed API limits or are invalid."
    if reason:
        return DeliveryInstruction(
            reference_index=index, status="unsupported", reason=reason
        )
    return DeliveryInstruction(
        reference_index=index, status="ready",
        endpoint="/workspace/features", method="POST",
    )


def _group(analysis_id, data, tool_names=()):
    areas = [
        (
            DeliveryInstruction(
                reference_index=i, status="ready",
                endpoint="/areas/geometry", method="GET",
            ) if area.area_code == area.area_code.strip() and len(area.area_code) <= 256
            else DeliveryInstruction(
                reference_index=i, status="unsupported",
                reason="Invalid geographic area code.",
            )
        )
        for i, area in enumerate(data.areas)
    ]
    layers = [_layer_instruction(i, ref) for i, ref in enumerate(data.layers)]
    return DeliveryGroup(
        analysis_id=analysis_id, areas=areas, layers=layers,
        source_ids=group_source_ids(data.areas, data.layers, tool_names),
        map_action="focus_results" if any(
            item.status == "ready" for item in areas + layers
        ) else "none",
    )


def build_workspace_delivery(result):
    """Never derive locations, metrics or identifiers from natural-language text."""

    validation = result.validation
    if (
        not result.success or validation is None or not validation.is_valid
        or not validation.has_evidence or validation.requires_clarification
    ):
        return None

    groups = [
        _group(analysis.analysis_id, analysis, (analysis.tool_name,))
        for analysis in result.analyses
        if analysis.status == "available" and (
            analysis.areas or analysis.layers or analysis.metrics or analysis.limitations
        )
    ]
    # Do not duplicate the same aggregate and per-analysis visualization.
    if not groups and result.visualization is not None:
        groups.append(_group(None, result.visualization, result.tools_used))
    return WorkspaceDelivery(groups=groups) if groups else None
