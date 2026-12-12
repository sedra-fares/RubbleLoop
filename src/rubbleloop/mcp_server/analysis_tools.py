
"""MCP wrappers for RubbleLoop spatial analysis functions."""
from rubbleloop.analysis.buffer_proximity import (
    find_features_within_distance,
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

def get_debris_statistics() -> dict:
    """Return Gaza-wide estimated debris statistics in metric tonnes.

    Includes total known debris, descriptive statistics, percentiles,
    and counts of known, missing, zero, and positive debris cells.

    Uses the UNEP July 2025 debris estimates.
    Missing quantities are not equivalent to zero.
    This tool does not provide locality-specific statistics.
    """
    result = analyze_debris_distribution(PROJECT_ROOT)

    return _json_safe(result)


def get_debris_by_area(
    area_type: Literal["locality", "neighborhood"],
    area_code: str | None = None,
    limit: int = 10,
) -> dict:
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

    return _json_safe({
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



def get_building_damage(
    group_by: Literal[
        "damage_class", "governorate", "municipality"
    ] = "damage_class",
    area_name: str | None = None,
) -> dict:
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

    return _json_safe({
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
    })


def get_debris_clusters(
    eps: float = 250.0,
    min_samples: int = 5,
    limit: int = 10,
) -> dict:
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

    return _json_safe({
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
    })


def find_nearby_features(
    target_layer: Literal[
        "critical_facility_points_gaza",
        "critical_facility_polygons_gaza",
        "unosat_roads_gaza",
        "unosat_buildings_gaza",
        "residential_areas_gaza",
    ],
    distance_m: float = 500.0,
    limit: int = 20,
) -> dict:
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

    return _json_safe({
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
    })

def get_road_damage(
    distance_m: float = 100.0,
) -> dict:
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

    return _json_safe({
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
    })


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
    osm_id: str | None = None,
    limit: int = 10,
) -> dict:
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

    return _json_safe({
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
    })


def get_population_exposure(
    osm_id: str | None = None,
    limit: int = 10,
) -> dict:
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

    return _json_safe({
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
    })

def get_priority_ranking(
    osm_id: str | None = None,
    limit: int = 10,
) -> dict:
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

    return _json_safe({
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
    })
