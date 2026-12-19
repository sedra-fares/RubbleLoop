"""Attach compact references only after the analytical output validates."""

import json
from typing import TypeVar

from . import schemas as s
from .visualization import AreaProfile, layer_profile

Output = TypeVar("Output", bound=s.SpatialToolOutput)

_RESIDENTIAL = {
    s.ResidentialExposureOutput: "residential_areas_gaza",
    s.ResidentialDebrisExposureOutput: "residential_areas_gaza",
    s.PopulationExposureOutput: "residential_population_exposure",
    s.PriorityRankingOutput: "residential_priority",
}


def spatial_result(model: type[Output], payload: dict, *, native_ids=()) -> Output:
    result = model.model_validate(payload)
    metadata = s.SpatialMetadata(
        analysis_type=model.__name__.removesuffix("Output"),
        limitations=list(getattr(result, "limitations", [])),
    )

    def area(kind, code, name=None):
        if code.strip() and code == code.strip() and len(code) <= 256:
            metadata.areas.append(s.SpatialAreaReference(
                area_type=kind, area_code=code, name=name
            ))

    def metric(label, value, unit):
        metadata.metrics.append(s.SpatialMetric(label=label, value=value, unit=unit))

    def reference(layer, field, values, **params):
        ids = [str(value) for value in values]
        if not ids:
            return
        if len(set(ids)) != len(ids) or any(
            not token or token.strip() != token or len(token) > 256
            or token.lower() in {"none", "nan", "null", "<na>", "nat"}
            or (field == "fid" and not token.isascii())
            or (field == "fid" and not token.isdecimal())
            for token in ids
        ):
            metadata.limitations.append("Missing, invalid or duplicate feature identifiers.")
            return
        metadata.feature_refs.append(s.SpatialFeatureReference(
            layer_name=layer, id_field=field, feature_ids=ids, **params
        ))

    if model in _RESIDENTIAL:
        reference(_RESIDENTIAL[model], "osm_id", (r.osm_id for r in result.results))
        metric("Returned residential areas", result.returned_areas, "areas")
    elif isinstance(result, (s.FeaturesByAreaOutput, s.NearbyFeaturesOutput)):
        # Both selections preserve load_vector_layer's fid_as_index=True.
        # Facility source_fid attributes belong to a different namespace.
        if isinstance(result, s.FeaturesByAreaOutput):
            area(result.area_type, result.area_code)
            reference(result.layer_name, "fid", (r.source_fid for r in result.results))
        else:
            reference(result.target_layer, "fid", native_ids)
            metric("Search radius", result.distance_m, "metres")
        metric("Matched features", result.matched_features, "features")
        metric("Returned features", result.returned_features, "features")
        if result.returned_features < result.matched_features:
            metadata.limitations.append("References cover only the returned features.")
    elif isinstance(result, (s.DebrisClustersOutput, s.ClusterFacilityProximityOutput)):
        if isinstance(result, s.DebrisClustersOutput):
            rows = result.clusters
            metric("Noise cells", result.noise_cells, "cells")
        else:
            rows = result.results
            metric("Facility search radius", result.distance_m, "metres")
            metadata.limitations.append("Only cluster footprints are referenced.")
        reference("debris_hotspots", "cluster_id", (r.cluster_id for r in rows),
                  eps=result.eps, min_samples=result.min_samples)
        metric("Returned clusters", result.returned_clusters, "clusters")
    elif isinstance(result, s.PopulationNearDebrisOutput):
        # Same ordered components and compact JSON as serialize_feature_collection.
        token = json.dumps([result.layer, result.distance_m], separators=(",", ":"))
        reference("population_near_debris_exposure", "feature_id", [token],
                  distance_m=result.distance_m)
        metric("Estimated population near debris", result.estimated_population, result.unit)
    elif isinstance(result, s.DebrisStatisticsOutput):
        metric("Total known debris", result.total_known_debris_tonnes, "metric tonnes")
        metric("Mean debris per known cell", result.mean_debris_tonnes, "metric tonnes")
    elif isinstance(result, s.BuildingDamageOutput):
        metric("Selected building records", result.selected_feature_count, "records")
    elif isinstance(result, s.RoadDamageOutput):
        metric("Road length", result.total_road_length_m, result.length_unit)
        metric("Building search radius", result.distance_m, "metres")
    elif isinstance(result, s.DebrisByAreaOutput):
        for row in result.results:
            if isinstance(row, s.LocalityDebrisRecord):
                area("locality", row.locality_code, row.NAMEEN)
            else:
                area("neighborhood", row.neighborhood_code, row.Neighbourh)
        metric("Returned areas", result.returned_areas, "areas")
    elif isinstance(result, s.LocalityPriorityComparisonOutput):
        for row in result.results:
            area("locality", row.locality_code, row.name_en or row.name_ar)
        metric("Returned localities", result.returned_localities, "localities")
    elif isinstance(result, s.LocalityPopulationOutput):
        area("locality", result.locality_code, result.name_en or result.name_ar)
        metric(f"{result.year} population ({result.data_type})", result.population, result.unit)
    elif isinstance(result, s.LocationResolutionOutput):
        if result.status != "resolved" or len(result.matches) != 1:
            return result
        match = result.matches[0]
        area(match.area_type, match.area_code, match.name_en or match.name_ar)
    elif isinstance(result, s.AreaRelationshipsOutput):
        for item in [result.selected_area, *(r.related_area for r in result.results)]:
            area(item.area_type, item.area_code, item.name_en or item.name_ar)

    if metadata.areas:
        metadata.map_profiles.append(AreaProfile())
    truncated = None
    if isinstance(result, (s.FeaturesByAreaOutput, s.NearbyFeaturesOutput)):
        truncated = result.returned_features < result.matched_features
    elif isinstance(result, s.DebrisClustersOutput):
        truncated = result.returned_clusters < result.cluster_count
    elif isinstance(result, s.ClusterFacilityProximityOutput) and result.cluster_id is None:
        truncated = result.returned_clusters < result.summary.total_clusters
    elif model in _RESIDENTIAL and result.osm_id is None:
        summary = result.summary
        total = (summary.total_residential_zones if isinstance(result, s.PopulationExposureOutput)
                 else summary.total_residential_areas)
        truncated = result.returned_areas < total
    for index, ref in enumerate(metadata.feature_refs):
        profile = layer_profile(ref.layer_name, index, truncated)
        if profile is not None:
            metadata.map_profiles.append(profile)

    if metadata.areas or metadata.metrics or metadata.feature_refs:
        result.spatial_metadata = metadata
    return result
