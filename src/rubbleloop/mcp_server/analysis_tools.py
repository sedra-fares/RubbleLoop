
"""MCP wrappers for RubbleLoop spatial analysis functions."""
from rubbleloop.analysis.buffer_proximity import (
    find_features_within_distance,
)
from rubbleloop.analysis.locality_priority_comparison import (
    analyze_locality_priority_comparison,
)

from rubbleloop.mcp_server.schemas import (
    LocalityPriorityComparisonOutput,
)
from rubbleloop.analysis.priority_scoring import (
    WEIGHTS as PRIORITY_WEIGHTS,
)
from rubbleloop.mcp_server.schemas import (
    BuildingDamageOutput,
    RoadDamageOutput,
    NearbyFeaturesOutput,
)
from rubbleloop.analysis.debris_clusters_facilities import (
    analyze_debris_clusters_facilities,
)

from rubbleloop.mcp_server.schemas import (
    ClusterFacilityProximityOutput,
)
from rubbleloop.analysis.population_near_debris import (
    analyze_population_near_debris,
)

from rubbleloop.mcp_server.schemas import (
    PopulationNearDebrisOutput,
)
from rubbleloop.mcp_server.schemas import (
    ResidentialExposureOutput,
    PopulationExposureOutput,
    PriorityRankingOutput,
)
from rubbleloop.mcp_server.schemas import (
    DebrisStatisticsOutput,
    DebrisByAreaOutput,
    DebrisClustersOutput,
)
from rubbleloop.analysis.residential_debris_exposure import (
    analyze_residential_debris_exposure,
)
from typing import Annotated
from pydantic import Field

from rubbleloop.mcp_server.schemas import (
    ResidentialDebrisExposureOutput,
)
from pyproj import CRS as PyprojCRS
from rasterio.crs import CRS as RasterioCRS
from datetime import date, datetime
from rubbleloop.analysis.residential_exposure import (
    analyze_residential_exposure,
)
from rubbleloop.analysis.population_exposure import (
    analyze_population_exposure,
)
from rubbleloop.analysis.priority_scoring import (
    analyze_priority_scoring,
)
import numpy as np
import pandas as pd
from rubbleloop.analysis.road_proximity_damage import (
    load_road_and_building_layers,
    analyze_road_proximity_damage,
    summarize_road_damage,
)
from rubbleloop.data_access.spatial import load_vector_layer
from rubbleloop.mcp_server.spatial_output import spatial_result
from pathlib import Path
import math
from rubbleloop.analysis.building_damage_distribution import (
    analyze_building_damage_distribution,
)
from rubbleloop.analysis.debris_clustering import (
    analyze_debris_clustering,
)
from rubbleloop.analysis.debris_distribution import (
    analyze_debris_distribution,
)
from typing import Literal

from rubbleloop.analysis.debris_quantity_by_locality_neighborhood import (
    analyze_debris_quantity_by_locality_neighborhood,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
ROAD_REFERENCE_LIMIT = 5000

def _json_safe(value):
    """Convert spatial analysis results to JSON-compatible values."""

    if value is None or value is pd.NA or value is pd.NaT:
        return None

    if isinstance(value, dict):
        return {
            key: _json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]

    if isinstance(value, (PyprojCRS, RasterioCRS)):
        return value.to_string()

    if isinstance(value, np.datetime64):
        return _json_safe(pd.Timestamp(value))

    if isinstance(value, np.generic):
        return _json_safe(value.item())

    if isinstance(value, float) and not math.isfinite(value):
        return None

    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()

    return value

def get_debris_statistics() -> DebrisStatisticsOutput:
    """Return Gaza-wide estimated debris statistics in metric tonnes.

    Includes total known debris, descriptive statistics, percentiles,
    and counts of known, missing, zero, and positive debris cells.

    Uses the UNEP July 2025 debris estimates.
    Missing quantities are not equivalent to zero.
    This tool does not provide locality-specific statistics.
    """
    result = analyze_debris_distribution(PROJECT_ROOT)
    return spatial_result(DebrisStatisticsOutput,
        _json_safe(result)
    )


def get_debris_by_area(
    area_type: Literal["locality", "neighborhood"],
    area_code: Annotated[
    str, Field(min_length=1, pattern=r"\S")
] | None = None,
    limit: Annotated[int, Field(ge=1, le=193, strict=True)] = 10,
) -> DebrisByAreaOutput:
    """Return estimated debris quantities by locality or neighborhood.

    Args:
        area_type: Geographic level: locality or neighborhood.
        area_code: Optional exact geographic identifier.
            If omitted, return areas ranked by debris quantity.
        limit: Maximum number of ranked areas to return (1-193).

    Quantities are estimated in metric tonnes using UNEP July 2025
    data and proportional spatial intersection.

    Unknown debris quantities are excluded. A zero result does
    not necessarily indicate absence of debris.
    """
    if area_type not in ("locality", "neighborhood"):
        raise ValueError("Invalid area_type")

    if not 1 <= limit <= 193:
        raise ValueError("limit must be between 1 and 193")

    result = analyze_debris_quantity_by_locality_neighborhood(
        PROJECT_ROOT
    )

    if area_type == "locality":
        rows = result["debris_by_locality"]
        code_field = "locality_code"
    else:
        rows = result["debris_by_neighborhood"]
        code_field = "neighborhood_code"

    if area_code is not None:
        selected = [
            row for row in rows
            if row[code_field] == area_code
        ]

        if not selected:
            raise ValueError(
                f"No {area_type} found with code {area_code}"
            )
    else:
        selected = sorted(
            rows,
            key=lambda row: row["debris_tonnes"],
            reverse=True,
        )[:limit]

    return spatial_result(DebrisByAreaOutput,
        _json_safe({
            "area_type": area_type,
            "area_code": area_code,
            "unit": "metric tonnes",
            "source": "UNEP July 2025",
            "method": "Proportional spatial intersection",
            "total_available_areas": len(rows),
            "returned_areas": len(selected),
            "results": selected,
            "limitations": [
                "Unknown debris quantities are excluded.",
                "Zero estimated tonnes does not confirm absence of debris.",
                "Debris is assumed uniformly distributed within each cell.",
            ],
        })
    )



def get_building_damage(
    group_by: Literal[
        "damage_class", "governorate", "municipality"
    ] = "damage_class",
    area_name: Annotated[
    str, Field(min_length=1, pattern=r"\S")
] | None = None,
) -> BuildingDamageOutput:
    """Return UNOSAT building damage distribution statistics.

    Args:
        group_by: Group results by damage class, governorate,
            or municipality.
        area_name: Optional exact governorate or municipality
            name. Returns damage classes within that area.

    Counts represent recorded building damage features,
    not necessarily all buildings in Gaza.
    """
    fields = {
        "damage_class": "damage_class_distribution",
        "governorate": "governorate_distribution",
        "municipality": "municipality_distribution",
    }

    if group_by not in fields:
        raise ValueError("Invalid group_by")

    if area_name is not None and group_by == "damage_class":
        raise ValueError(
            "area_name requires governorate or municipality"
        )

    result = analyze_building_damage_distribution(PROJECT_ROOT)

    if area_name is None:
        rows = result[fields[group_by]]
    else:
        rows = [
            row
            for row in result[f"damage_by_{group_by}"]
            if str(row[group_by]).casefold()
            == area_name.strip().casefold()
        ]

        if not rows:
            raise ValueError(f"Area not found: {area_name}")

    native_ids = []
    try:
        features = load_vector_layer(
            PROJECT_ROOT, "unosat_buildings_gaza",
            columns=["Governorate", "Municipality"], read_geometry=False,
        )
        if area_name is not None:
            field = {"governorate": "Governorate", "municipality": "Municipality"}[group_by]
            values = features[field].fillna("Unknown Municipality").replace("", "Unknown Municipality")
            features = features[values.astype(str).str.casefold() == area_name.strip().casefold()]
        if len(features) == sum(row["building_count"] for row in rows):
            native_ids = features.index[:5000].tolist()
    except (FileNotFoundError, KeyError):
        # The statistics remain usable if the source feature selection is absent.
        pass

    return spatial_result(BuildingDamageOutput, _json_safe({
        "source": "UNOSAT",
        "group_by": group_by,
        "area_name": area_name,
        "total_recorded_features_gaza": result["total_buildings"],
        "selected_feature_count": sum(
            row["building_count"] for row in rows
        ),
        "results": rows,
        "limitations": [
            "Counts represent recorded assessment features.",
            "Results do not establish the percentage of all "
            "existing buildings that are damaged.",
        ],
    }), native_ids=native_ids)


def get_debris_clusters(
    eps: Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)] = 250.0,
    min_samples: Annotated[int, Field(ge=1, strict=True)] = 5,
    limit: Annotated[int, Field(ge=1, le=100, strict=True)] = 10,
) -> DebrisClustersOutput:
    """Return spatial debris clusters ranked by known debris tonnes.

    Args:
        eps: DBSCAN neighborhood distance in metres.
        min_samples: Minimum samples required for a core point.
        limit: Maximum number of clusters returned (1-100).

    Clustering uses debris polygon centroids, including cells
    with missing quantities. It is not weighted by debris mass.
    """
    if not math.isfinite(eps) or eps <= 0:
        raise ValueError("eps must be positive and finite")

    if min_samples < 1:
        raise ValueError("min_samples must be positive")

    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    result = analyze_debris_clustering(
        PROJECT_ROOT,
        eps=eps,
        min_samples=min_samples,
    )

    clusters = sorted(
        result["clusters"],
        key=lambda row: row["total_known_debris_tonnes"],
        reverse=True,
    )[:limit]

    return spatial_result(DebrisClustersOutput, _json_safe({
        "source": "UNEP July 2025",
        "algorithm": result["algorithm"],
        "crs": result["crs"],
        "eps": result["eps"],
        "min_samples": result["min_samples"],
        "total_cells": result["total_cells"],
        "cluster_count": result["cluster_count"],
        "noise_cells": result["noise_cells"],
        "returned_clusters": len(clusters),
        "unit": "metric tonnes",
        "clusters": clusters,
        "limitations": [
            "Clusters are based on spatial proximity of cells.",
            "Clustering includes cells with unknown quantities.",
            "Unknown debris quantities are excluded from totals.",
            "Noise cells are not included in ranked clusters.",
        ],
    }))


def find_nearby_features(
    target_layer: Literal[
        "critical_facility_points_gaza",
        "critical_facility_polygons_gaza",
        "unosat_roads_gaza",
        "unosat_buildings_gaza",
        "residential_areas_gaza",
    ],
    distance_m: Annotated[
        float, Field(gt=0, allow_inf_nan=False, strict=True)
    ] = 500.0,
    limit: Annotated[int, Field(ge=1, le=100, strict=True)] = 20,
) -> NearbyFeaturesOutput:
    """Find target features near cells with positive debris estimates.

    Args:
        target_layer: Target spatial dataset.
        distance_m: Maximum proximity distance in metres.
        limit: Maximum number of feature records returned.

    Proximity does not establish actual damage, accessibility,
    or safety.
    """
    allowed_layers = {
    "critical_facility_points_gaza",
    "critical_facility_polygons_gaza",
    "unosat_roads_gaza",
    "unosat_buildings_gaza",
    "residential_areas_gaza",
}

    if target_layer not in allowed_layers:
        raise ValueError("Unsupported target layer")

    if not math.isfinite(distance_m) or distance_m <= 0:
        raise ValueError("distance_m must be positive and finite")

    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    debris = load_vector_layer(
        PROJECT_ROOT,
        "unep_debris_gaza",
        columns=["debris_0725"],
    )

    debris = debris.loc[debris["debris_0725"] > 0].copy()

    target = load_vector_layer(PROJECT_ROOT, target_layer)

    if debris.empty or target.empty:
        nearby = target.iloc[:0].copy()
    else:
        nearby = find_features_within_distance(
            debris[["geometry"]],
            target,
            distance_m,
        )

    records = nearby.head(limit).drop(
        columns=nearby.geometry.name
    )

    return spatial_result(NearbyFeaturesOutput, _json_safe({
        "source_layer": "unep_debris_gaza",
        "target_layer": target_layer,
        "distance_m": distance_m,
        "total_target_features": len(target),
        "matched_features": len(nearby),
        "returned_features": len(records),
        "results": records.to_dict(orient="records"),
        "limitations": [
            "Only cells with positive known debris are used.",
            "Proximity does not confirm damage or safety.",
            "Facility records may represent duplicate real-world facilities.",
            "Returned features are not ranked by distance.",
        ],
    }), native_ids=records.index)

def get_road_damage(
    distance_m: Annotated[
        float, Field(gt=0, allow_inf_nan=False, strict=True)
    ] = 100.0,
) -> RoadDamageOutput:
    """Return UNOSAT road damage and building proximity statistics.

    Args:
        distance_m: Distance in metres used to count nearby
            building assessment features for each road segment.

    Road lengths are geometry-derived and measured in metres.
    Nearby building counts may include repeated features
    across different road segments.
    """
    if not math.isfinite(distance_m) or distance_m <= 0:
        raise ValueError("distance_m must be positive and finite")

    roads, buildings = load_road_and_building_layers(
        PROJECT_ROOT
    )

    analysis = analyze_road_proximity_damage(
        roads,
        buildings,
        distance_m,
    )

    result = summarize_road_damage(analysis)

    return spatial_result(RoadDamageOutput, _json_safe({
        "source": "UNOSAT",
        "distance_m": distance_m,
        "length_unit": "metres",
        **result,
        "limitations": [
            "Nearby building counts are not unique across roads.",
            "Road damage codes retain their original source values.",
            "Proximity is measured against building assessment features.",
            "Results do not establish current road passability.",
        ],
    }), native_ids=analysis["OBJECTID"].head(ROAD_REFERENCE_LIMIT).tolist())


def _select_residential_results(
    rows: list[dict],
    ranking_field: str,
    osm_id: str | None,
    limit: int,
) -> list[dict]:
    """Select a specific residential area or return ranked results."""

    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    if osm_id is not None:
        selected = [
            row for row in rows
            if str(row["osm_id"]) == osm_id
        ]

        if not selected:
            raise ValueError(
                f"Residential area not found: {osm_id}"
            )

        return selected

    return sorted(
        rows,
        key=lambda row: row[ranking_field],
        reverse=True,
    )[:limit]


def get_residential_exposure(
    osm_id: Annotated[
    str, Field(min_length=1, pattern=r"\S")
] | None = None,
    limit: Annotated[int, Field(ge=1, le=100, strict=True)] = 10,
) -> ResidentialExposureOutput:
    """Return building assessment exposure within residential areas.

    Args:
        osm_id: Optional exact OSM residential area identifier.
            This is not a locality or neighborhood code.
        limit: Maximum number of ranked residential areas (1-100).

    Results are ranked by recorded UNOSAT features located
    within mapped residential polygons.
    """
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    result = analyze_residential_exposure(PROJECT_ROOT)

    rows = result["exposure_by_residential_area"]

    selected = _select_residential_results(
        rows,
        "exposed_site_count",
        osm_id,
        limit,
    )

    summary = {
        key: value
        for key, value in result.items()
        if key != "exposure_by_residential_area"
    }

    return spatial_result(ResidentialExposureOutput, _json_safe({
        "source": "UNOSAT and OSM",
        "osm_id": osm_id,
        "summary": summary,
        "returned_areas": len(selected),
        "results": selected,
        "limitations": [
            "Only mapped residential polygons are analyzed.",
            "Exposure refers to recorded building assessment features.",
            "This analysis does not directly measure debris exposure.",
            "Counts across overlapping areas may include repeated features.",
        ],
    }))


def get_population_exposure(
    osm_id: Annotated[
        str, Field(min_length=1, pattern=r"\S")
    ] | None = None,
    limit: Annotated[int, Field(ge=1, le=100, strict=True)] = 10,
) -> PopulationExposureOutput:
    """Return estimated population within mapped residential zones.

    Args:
        osm_id: Optional exact OSM residential area identifier.
        limit: Maximum number of ranked residential areas (1-100).

    Uses WorldPop 2025 raster estimates with pixel-center
    inclusion and all-touched sensitivity comparison.
    """
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    result = analyze_population_exposure(PROJECT_ROOT)

    rows = result["population_by_residential_area"]

    selected = _select_residential_results(
        rows,
        "estimated_population",
        osm_id,
        limit,
    )

    summary = {
        key: value
        for key, value in result.items()
        if key != "population_by_residential_area"
    }

    return spatial_result(PopulationExposureOutput, _json_safe({
        "source": "WorldPop 2025 and OSM",
        "osm_id": osm_id,
        "unit": "estimated people",
        "summary": summary,
        "returned_areas": len(selected),
        "results": selected,
        "limitations": [
            "Population values are modeled estimates.",
            "Only mapped residential zones are included.",
            "Results do not represent the entire Gaza population.",
            "NoData pixels are excluded from population estimates.",
            "Population totals may overlap across residential zones.",
            "This analysis does not directly count people near debris.",
        ],
    }))

def get_priority_ranking(
    osm_id: Annotated[
        str, Field(min_length=1, pattern=r"\S")
    ] | None = None,
    limit: Annotated[int, Field(ge=1, le=100, strict=True)] = 10,
) -> PriorityRankingOutput:
    """Return reconstruction priority scores for residential areas.

    Args:
        osm_id: Optional exact OSM residential area identifier.
            Returns its score, rank, and criterion scores.
        limit: Maximum number of ranked residential areas (1-100).

    Uses the existing weighted multi-criteria analysis:
    building damage 40%, debris 30%, population 20%,
    and critical facility proximity 10%.

    Scores range from 0 to 100 and are relative to the
    analyzed residential areas.
    """
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    result = analyze_priority_scoring(PROJECT_ROOT)

    rows = result["priority_by_residential_area"]

    selected = _select_residential_results(
        rows,
        "final_priority_score",
        osm_id,
        limit,
    )

    fields = (
        "osm_id",
        "name",
        "building_damage_score",
        "debris_score",
        "population_exposure_score",
        "critical_facilities_proximity_score",
        "final_priority_score",
        "priority_rank",
    )

    selected = [
        {field: row[field] for field in fields}
        for row in selected
    ]

    return spatial_result(PriorityRankingOutput, _json_safe({
        "source": "UNOSAT, UNEP, WorldPop and OSM",
        "osm_id": osm_id,
        "summary": result["summary"],
        "weights": result["weights"],
        "returned_areas": len(selected),
        "results": selected,
        "limitations": [
            "Scores are relative planning indicators.",
            "Only mapped residential areas are ranked.",
            "Debris allocation assumes uniform distribution within cells.",
            "Missing observations can affect criterion scores.",
            "Facility proximity does not confirm facility operation.",
            "Scores do not establish safe debris removal conditions.",
        ],
    }))


def get_residential_debris_exposure(
    osm_id: Annotated[
        str, Field(min_length=1, pattern=r"\S")
    ] | None = None,
    rank_by: Literal[
        "allocated_debris_tonnes",
        "debris_tonnes_per_km2",
    ] = "allocated_debris_tonnes",
    limit: Annotated[int, Field(ge=1, le=100, strict=True)] = 10,
) -> ResidentialDebrisExposureOutput:
    """Return estimated debris exposure within mapped residential areas.

    Args:
        osm_id: Optional exact OSM residential area identifier.
        rank_by: Rank by allocated debris tonnes or debris density.
        limit: Maximum number of returned areas (1-100).

    Uses UNEP July 2025 debris estimates and proportional
    spatial intersection with mapped residential polygons.

    Overlapping residential polygons are handled to avoid
    double-counting source-cell debris quantities.
    """

    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    if rank_by not in (
        "allocated_debris_tonnes",
        "debris_tonnes_per_km2",
    ):
        raise ValueError("Invalid ranking criterion")

    analysis = analyze_residential_debris_exposure(
        PROJECT_ROOT
    )

    total_debris = float(
        analysis["allocated_debris_tonnes"].sum()
    )

    records = analysis.drop(
        columns=[analysis.geometry.name]
    ).copy()

    records["osm_id"] = records["osm_id"].astype(str)

    records = records.sort_values(
        [rank_by, "osm_id"],
        ascending=[False, True],
    ).reset_index(drop=True)

    records["rank"] = records.index + 1

    if osm_id is not None:
        selected = records[
            records["osm_id"] == osm_id
        ]

        if selected.empty:
            raise ValueError(
                f"Unknown residential area: {osm_id}"
            )
    else:
        selected = records.head(limit)

    return spatial_result(ResidentialDebrisExposureOutput, _json_safe({
        "source": "UNEP July 2025 and OSM residential areas",
        "osm_id": osm_id,
        "rank_by": rank_by,
        "summary": {
            "total_residential_areas": len(records),
            "total_allocated_debris_tonnes": total_debris,
        },
        "units": {
            "allocated_debris_tonnes": "metric tonnes",
            "residential_area_km2": "square kilometres",
            "debris_tonnes_per_km2": "tonnes per square kilometre",
        },
        "returned_areas": len(selected),
        "results": selected.to_dict(orient="records"),
        "limitations": [
            "Results cover mapped residential polygons only.",
            "Debris is assumed uniformly distributed within each source cell.",
            "Overlapping residential areas are handled to avoid double-counting.",
            "Unknown or invalid debris estimates are excluded.",
            "Zero allocated debris does not establish absence of debris.",
            "Residential area names may be missing.",
            "OSM identifiers are not locality or neighborhood codes.",
            "Results do not establish actual safety or removal feasibility.",
        ],
    }))


def get_population_near_debris(
    distance_m: Annotated[
        float,
        Field(gt=0, allow_inf_nan=False, strict=True),
    ] = 100.0,
) -> PopulationNearDebrisOutput:
    """
    Estimate population within a specified distance of known
    positive debris cells across the Gaza study area.

    Distance is measured in meters. Overlapping debris buffers
    are dissolved to avoid double-counting population.

    Returns WorldPop population estimates using pixel-center
    inclusion and an all-touched sensitivity comparison.
    """
    if (
        isinstance(distance_m, bool)
        or not isinstance(distance_m, (int, float))
        or not np.isfinite(distance_m)
        or distance_m <= 0
    ):
        raise ValueError(
            "distance_m must be a positive finite number."
        )

    analysis = analyze_population_near_debris(
        repository_root=PROJECT_ROOT,
        distance_m=distance_m,
    )

    row = analysis.drop(columns="geometry").iloc[0].to_dict()

    return spatial_result(PopulationNearDebrisOutput,
        _json_safe({
            "source": "UNEP July 2025 and WorldPop 2025",
            **row,
            "zonal_method": "pixel_center",
            "sensitivity_method": "all_touched",
            "unit": "people",
            "limitations": [
                "Population values are modeled estimates, not verified current residents.",
                "Only debris cells with known positive quantities are included.",
                "Unknown debris quantities are excluded.",
                "Overlapping buffers are dissolved to avoid double-counting population.",
                "Pixel-center inclusion is the primary estimation method.",
                "All-touched inclusion is a sensitivity comparison.",
                "The buffered area is not explicitly clipped to Gaza's administrative boundary.",
                "Results cover the study area rather than individual localities or neighborhoods.",
                "Proximity to debris does not establish actual health risk or safe removal conditions.",
            ],
        })
    )

def get_cluster_facility_proximity(
    distance_m: Annotated[
        float,
        Field(gt=0, allow_inf_nan=False, strict=True),
    ] = 1000.0,
    eps: Annotated[
        float,
        Field(gt=0, allow_inf_nan=False, strict=True),
    ] = 250.0,
    min_samples: Annotated[
        int,
        Field(ge=1, strict=True),
    ] = 5,
    cluster_id: Annotated[
        int,
        Field(ge=0, strict=True),
    ] | None = None,
    limit: Annotated[
        int,
        Field(ge=1, le=100, strict=True),
    ] = 10,
    facility_limit: Annotated[
        int,
        Field(ge=1, le=100, strict=True),
    ] = 10,
) -> ClusterFacilityProximityOutput:
    """
    Identify critical facility points near DBSCAN debris clusters.

    Distances and eps are measured in meters.
    Clusters are ranked by nearby facility count.
    Facilities within each cluster are sorted by distance.

    Provide cluster_id to inspect a specific cluster generated
    using the same eps and min_samples parameters.

    Returned records are limited while full analysis counts
    are preserved.
    """

    for name, value in (
        ("distance_m", distance_m),
        ("eps", eps),
    ):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not np.isfinite(value)
            or value <= 0
        ):
            raise ValueError(
                f"{name} must be a positive finite number."
            )

    if type(min_samples) is not int or min_samples < 1:
        raise ValueError(
            "min_samples must be a positive integer."
        )

    if cluster_id is not None and (
        type(cluster_id) is not int or cluster_id < 0
    ):
        raise ValueError(
            "cluster_id must be a non-negative integer."
        )

    for name, value in (
        ("limit", limit),
        ("facility_limit", facility_limit),
    ):
        if type(value) is not int or not 1 <= value <= 100:
            raise ValueError(
                f"{name} must be an integer between 1 and 100."
            )

    analysis = analyze_debris_clusters_facilities(
        repository_root=PROJECT_ROOT,
        distance_m=distance_m,
        eps=eps,
        min_samples=min_samples,
    )

    summary = dict(analysis["summary"])
    clusters = analysis["cluster_facility_proximity"]

    # Normalize the empty-cluster summary.
    summary.setdefault(
        "clusters_without_nearby_facilities",
        summary["total_clusters"]
        - summary["clusters_with_nearby_facilities"],
    )

    summary.setdefault("analysis_crs", "EPSG:32636")

    total_matches = sum(
        cluster["nearby_facilities_count"]
        for cluster in clusters
    )

    if cluster_id is not None:
        selected = [
            cluster
            for cluster in clusters
            if cluster["cluster_id"] == cluster_id
        ]

        if not selected:
            raise ValueError(
                f"Cluster {cluster_id} was not found "
                "for the specified DBSCAN parameters."
            )
    else:
        selected = sorted(
            clusters,
            key=lambda cluster: (
                -cluster["nearby_facilities_count"],
                cluster["cluster_id"],
            ),
        )[:limit]

    results = []

    for cluster in selected:
        facilities = sorted(
            cluster["nearby_facilities"],
            key=lambda facility: facility["distance_m"],
        )

        returned = facilities[:facility_limit]

        results.append({
            **cluster,
            "nearby_facilities": returned,
            "returned_facilities": len(returned),
            "facilities_truncated": (
                len(facilities) > len(returned)
            ),
        })

    return spatial_result(ClusterFacilityProximityOutput,
        _json_safe({
            "source": "UNEP July 2025 and OSM critical facility points",
            "algorithm": "DBSCAN",
            "eps": eps,
            "min_samples": min_samples,
            "distance_m": distance_m,
            "cluster_id": cluster_id,
            "summary": summary,
            "total_cluster_facility_matches": total_matches,
            "returned_clusters": len(results),
            "results": results,
            "limitations": [
                "Only critical facility point features are included.",
                "DBSCAN clusters include debris cells with unknown or zero quantities.",
                "Clusters represent spatial groupings of cells, not necessarily high debris quantities.",
                "DBSCAN noise cells are excluded.",
                "The same facility may occur near multiple clusters.",
                "Total cluster-facility matches are not unique facility counts.",
                "Distances are measured between facility points and dissolved cluster geometries.",
                "The nearest facility may be outside the requested proximity threshold.",
                "Cluster identifiers depend on the clustering parameters and input dataset.",
                "Facility names and classifications may be missing.",
                "Returned records may be truncated while summary counts cover the full analysis.",
                "Proximity does not establish facility damage, operational status, or safe removal conditions.",
            ],
        })
    )


def get_locality_priority_comparison(
    locality_code: Annotated[
        str,
        Field(min_length=1, pattern=r"\S"),
    ] | None = None,
    population_year: Annotated[
        int,
        Field(ge=2017, le=2026, strict=True),
    ] = 2026,
    include_unscored: Annotated[
        bool,
        Field(strict=True),
    ] = False,
    limit: Annotated[
        int,
        Field(ge=1, le=33, strict=True),
    ] = 10,
) -> LocalityPriorityComparisonOutput:
    """
    Compare residential-area priority scores across Gaza localities.

    Localities are ranked by mean priority score of their mapped
    residential areas, not by comprehensive locality-wide need.

    Provide locality_code to inspect a specific locality,
    including localities without priority data.

    Population year selects PCBS contextual population statistics
    and does not change the underlying priority scores.

    Missing priority scores are returned as null.
    """

    if locality_code is not None and (
        not isinstance(locality_code, str)
        or not locality_code.strip()
    ):
        raise ValueError(
            "locality_code must be a non-empty string."
        )

    if (
        type(population_year) is not int
        or not 2017 <= population_year <= 2026
    ):
        raise ValueError(
            "population_year must be an integer between 2017 and 2026."
        )

    if type(include_unscored) is not bool:
        raise ValueError(
            "include_unscored must be a boolean."
        )

    if type(limit) is not int or not 1 <= limit <= 33:
        raise ValueError(
            "limit must be an integer between 1 and 33."
        )

    analysis = analyze_locality_priority_comparison(
        repository_root=PROJECT_ROOT,
        population_year=population_year,
    )

    rows = _json_safe(
        analysis["locality_priority_comparison"]
    )

    results = []

    for row in rows:
        overlap = row["mean_overlap_pct"]

        # Correct negligible floating-point overshoot only.
        if (
            overlap is not None
            and 100 < overlap <= 100.000001
        ):
            overlap = 100.0

        results.append({
            "locality_code": str(row["locality_code"]),
            "name_en": row["NAMEEN"],
            "name_ar": row["NAMEAR"],
            "governorate_code": str(row["governorate_code"]),
            "residential_area_count": row["residential_area_count"],
            "mean_priority_score": row["mean_priority_score"],
            "max_priority_score": row["max_priority_score"],
            "highest_priority_rank": row["highest_priority_rank"],
            "mean_overlap_pct": overlap,
            "population": row["population"],
            "data_type": row["data_type"],
            "has_priority_data": (
                row["mean_priority_score"] is not None
            ),
        })

    if locality_code is not None:
        selected = [
            row for row in results
            if row["locality_code"] == locality_code
        ]

        if not selected:
            raise ValueError(
                f"Locality {locality_code} was not found."
            )

    else:
        selected = [
            row for row in results
            if include_unscored or row["has_priority_data"]
        ]

        selected = sorted(
            selected,
            key=lambda row: (
                not row["has_priority_data"],
                -(
                    row["mean_priority_score"]
                    if row["mean_priority_score"] is not None
                    else 0.0
                ),
                row["locality_code"],
            ),
        )[:limit]

    return spatial_result(LocalityPriorityComparisonOutput,
        _json_safe({
            "source": (
                "UNOSAT building damage, UNEP debris, "
                "OSM residential areas and critical facilities, "
                "WorldPop 2025, PCBS population and "
                "supplementary geographic boundaries"
            ),
            "locality_code": locality_code,
            "population_year": population_year,
            "include_unscored": include_unscored,
            "summary": analysis["summary"],
            "weights": PRIORITY_WEIGHTS.copy(),
            "score_scale": "0-100",
            "returned_localities": len(selected),
            "results": selected,
            "limitations": [
                "Priority scores cover mapped OSM residential areas only.",
                "Locality scores are arithmetic means of mapped residential-area priority scores.",
                "Localities without priority data must not be interpreted as having zero or low priority.",
                "Residential areas are assigned to the neighborhood with the largest positive spatial overlap.",
                "Neighborhoods are mapped to their dominant locality using spatial intersection relationships.",
                "The mapping does not establish official administrative membership.",
                "Highest priority rank refers to the best-ranked residential area within the locality, not the locality's own rank.",
                "PCBS population is contextual information and is not used to recalculate priority scores.",
                "PCBS pre-2023 projections do not represent verified current population or displacement.",
                "The underlying population exposure criterion uses WorldPop 2025.",
                "Priority scores are relative to the analyzed residential areas and selected criterion weights.",
                "Priority scores do not establish safe debris removal conditions or comprehensive reconstruction needs.",
            ],
        })
    )
