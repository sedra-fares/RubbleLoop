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
    native_ids = tuple(native_ids)
    metadata = s.SpatialMetadata(
        analysis_type=model.__name__.removesuffix("Output"),
        limitations=list(getattr(result, "limitations", [])),
    )

    def area(kind, code, name=None):
        if code.strip() and code == code.strip() and len(code) <= 256:
            metadata.areas.append(s.SpatialAreaReference(
                area_type=kind, area_code=code, name=name
            ))

    def metric(label, value, unit, comparison_group=None):
        metadata.metrics.append(s.SpatialMetric(
            label=label,
            value=value,
            unit=unit,
            comparison_group=comparison_group,
        ))

    def row_label(row, *name_fields):
        name = next(
            (
                row[field]
                for field in name_fields
                if isinstance(row.get(field), str) and row[field].strip()
            ),
            None,
        )
        code = next(
            (
                row[field]
                for field in ("locality_code", "neighborhood_code", "osm_id")
                if isinstance(row.get(field), str) and row[field].strip()
            ),
            None,
        )
        return str(name or code or "Unnamed area")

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
        if isinstance(result, s.ResidentialExposureOutput):
            for row in result.results:
                metric(
                    f"Exposed building sites - {row_label(row.model_dump(), 'name')}",
                    row.exposed_site_count,
                    "sites",
                    "exposed_building_sites_by_residential_area",
                )
        elif isinstance(result, s.PopulationExposureOutput):
            for row in result.results:
                metric(
                    f"Estimated population - {row_label(row.model_dump(), 'name')}",
                    row.estimated_population,
                    result.unit,
                    "population_by_residential_area",
                )
        elif isinstance(result, s.PriorityRankingOutput):
            for row in result.results:
                label = row_label(row.model_dump(), "name")
                metric(
                    f"Priority score - {label}",
                    row.final_priority_score,
                    "score",
                    "priority_score_by_residential_area",
                )
                metric(
                    f"Priority rank - {label}",
                    row.priority_rank,
                    "rank",
                    "priority_rank_by_residential_area",
                )
        elif isinstance(result, s.ResidentialDebrisExposureOutput):
            for row in result.results:
                label = row_label(row.model_dump(), "name")
                metric(
                    f"Allocated debris - {label}",
                    row.allocated_debris_tonnes,
                    "metric tonnes",
                    "allocated_debris_by_residential_area",
                )
                metric(
                    f"Debris density - {label}",
                    row.debris_tonnes_per_km2,
                    "tonnes per square kilometre",
                    "debris_density_by_residential_area",
                )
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
            for row in rows:
                metric(
                    f"Known debris - Cluster {row.cluster_id}",
                    row.total_known_debris_tonnes,
                    "metric tonnes",
                    "known_debris_by_cluster",
                )
        else:
            rows = result.results
            metric("Facility search radius", result.distance_m, "metres")
            metadata.limitations.append("Only cluster footprints are referenced.")
            for row in rows:
                metric(
                    f"Nearby facilities - Cluster {row.cluster_id}",
                    row.nearby_facilities_count,
                    "facilities",
                    "nearby_facilities_by_cluster",
                )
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
        if native_ids:
            reference("unosat_buildings_gaza", "fid", native_ids)
            if len(native_ids) < result.selected_feature_count:
                metadata.limitations.append(
                    "Map references cover only the first 5,000 selected building sites; "
                    "aggregate metrics cover all selected sites. The subset is not statistically representative."
                )
        else:
            metadata.limitations.append(
                "Selected building geometries are unavailable; statistics remain available."
            )
        for row in result.results:
            values = row.model_dump()
            if isinstance(row, s.DamageClassRecord):
                label = row.damage_label
            elif isinstance(row, s.DamageCategoryRecord):
                label = row.category
            else:
                label = " - ".join(
                    str(values[key])
                    for key in ("governorate", "municipality", "damage_label")
                    if values.get(key) is not None
                )
            metric(
                f"Recorded building damage - {label}",
                row.building_count,
                "records",
                "building_damage_records_by_category",
            )
    elif isinstance(result, s.RoadDamageOutput):
        if native_ids:
            reference(
                "road_damage_proximity",
                "OBJECTID",
                native_ids,
                distance_m=result.distance_m,
            )
            if len(native_ids) < result.total_road_segments:
                metadata.limitations.append(
                    "Map references cover only the first 5,000 road segments; "
                    "aggregate metrics cover all segments."
                )
        metric("Road length", result.total_road_length_m, result.length_unit)
        metric("Building search radius", result.distance_m, "metres")
        for row in result.by_road_type:
            label = row.road_type or "Unclassified"
            metric(
                f"Road segments - {label}",
                row.road_count,
                "segments",
                "road_segments_by_road_type",
            )
            metric(
                f"Road length - {label}",
                row.total_length_m,
                result.length_unit,
                "road_length_by_road_type",
            )
            metric(
                f"Nearby building records - {label}",
                row.nearby_buildings,
                "records",
                "nearby_building_records_by_road_type",
            )
        for row in result.by_damage_code:
            label = (
                "Unclassified"
                if row.road_damage_code is None
                else str(row.road_damage_code)
            )
            metric(
                f"Road segments - Damage code {label}",
                row.road_count,
                "segments",
                "road_segments_by_damage_code",
            )
            metric(
                f"Road length - Damage code {label}",
                row.total_length_m,
                result.length_unit,
                "road_length_by_damage_code",
            )
            metric(
                f"Nearby building records - Damage code {label}",
                row.nearby_buildings,
                "records",
                "nearby_building_records_by_damage_code",
            )
    elif isinstance(result, s.DebrisByAreaOutput):
        for row in result.results:
            if isinstance(row, s.LocalityDebrisRecord):
                area("locality", row.locality_code, row.NAMEEN)
            else:
                area("neighborhood", row.neighborhood_code, row.Neighbourh)
            label = row_label(
                row.model_dump(),
                "NAMEEN",
                "Neighbourh",
            )
            metric(
                f"Estimated debris - {label}",
                row.debris_tonnes,
                result.unit,
                "estimated_debris_by_area",
            )
            metric(
                f"Debris density - {label}",
                row.debris_tonnes_per_km2,
                "tonnes per square kilometre",
                "debris_density_by_area",
            )
        metric("Returned areas", result.returned_areas, "areas")
    elif isinstance(result, s.LocalityPriorityComparisonOutput):
        for row in result.results:
            area("locality", row.locality_code, row.name_en or row.name_ar)
            label = row_label(
                row.model_dump(),
                "name_en",
                "name_ar",
            )
            if row.mean_priority_score is not None:
                metric(
                    f"Mean priority score - {label}",
                    row.mean_priority_score,
                    "score",
                    "mean_priority_score_by_locality",
                )
            if row.max_priority_score is not None:
                metric(
                    f"Maximum priority score - {label}",
                    row.max_priority_score,
                    "score",
                    "maximum_priority_score_by_locality",
                )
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
    elif isinstance(result, s.RoadDamageOutput):
        truncated = bool(native_ids) and (
            len(native_ids) < result.total_road_segments
        )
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
