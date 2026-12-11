from pathlib import Path

import geopandas as gpd
import pandas as pd

from rubbleloop.data_access.spatial import load_vector_layer
from rubbleloop.analysis.population_exposure import (
    analyze_population_exposure,
)


# =========================================================
# Configuration
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[3]

RESIDENTIAL_LAYER = "residential_areas_gaza"
BUILDINGS_LAYER = "unosat_buildings_gaza"
DEBRIS_LAYER = "unep_debris_gaza"
FACILITIES_LAYER = "critical_facility_points_gaza"

RESIDENTIAL_ID_FIELD = "osm_id"
BUILDING_DAMAGE_FIELD = "Main_Damage_Site_Class_13"
DEBRIS_FIELD = "debris_0725"

ANALYSIS_CRS = "EPSG:32636"

WEIGHTS = {
    "building_damage": 40,
    "debris": 30,
    "population_exposure": 20,
    "critical_facilities_proximity": 10,
}

DAMAGE_SEVERITY = {
    1: 4,   # Destroyed
    2: 3,   # Severely damaged
    3: 2,   # Moderately damaged
    4: 1,   # Possibly damaged
    11: 1,  # Treated as possibly damaged
}


# =========================================================
# Validation
# =========================================================

def _validate_layer(layer, layer_name):
    """
    Validate a GeoDataFrame before spatial analysis.
    """

    if not isinstance(layer, gpd.GeoDataFrame):
        raise TypeError(
            f"{layer_name} must be a GeoDataFrame."
        )

    if layer.empty:
        raise ValueError(
            f"{layer_name} is empty."
        )

    if layer.crs is None:
        raise ValueError(
            f"{layer_name} has no CRS defined."
        )

    if layer.geometry.isna().any():
        raise ValueError(
            f"{layer_name} contains null geometries."
        )

    if layer.geometry.is_empty.any():
        raise ValueError(
            f"{layer_name} contains empty geometries."
        )

    if not layer.geometry.is_valid.all():
        raise ValueError(
            f"{layer_name} contains invalid geometries."
        )

    return layer


def _validate_required_fields(
    layer,
    required_fields,
    layer_name,
):
    """
    Validate that required fields exist in a layer.
    """

    missing_fields = [
        field
        for field in required_fields
        if field not in layer.columns
    ]

    if missing_fields:
        raise ValueError(
            f"{layer_name} is missing required fields: "
            f"{missing_fields}"
        )


# =========================================================
# Normalization
# =========================================================

def _normalize_series(series):
    """
    Normalize values to a 0-100 scale using min-max
    normalization.

    Higher input values receive higher scores.
    """

    series = pd.to_numeric(
        series,
        errors="coerce",
    ).fillna(0.0)

    minimum = series.min()
    maximum = series.max()

    if maximum == minimum:
        return pd.Series(
            0.0,
            index=series.index,
        )

    normalized = (
        (series - minimum)
        / (maximum - minimum)
    ) * 100

    return normalized.clip(0, 100)


def _normalize_inverse_series(series):
    """
    Normalize values inversely.

    Lower input values receive higher scores.
    """

    normalized = _normalize_series(series)

    return 100 - normalized


# =========================================================
# Building Damage Score
# =========================================================

def _calculate_building_damage_score(
    residential,
    buildings,
):
    """
    Calculate building damage scores for residential areas.

    The score is based on average damage severity.
    """

    residential = residential.copy().reset_index(
        drop=True
    )

    buildings = buildings.copy()

    residential["_area_row"] = range(
        len(residential)
    )

    buildings = buildings[
        buildings[BUILDING_DAMAGE_FIELD].isin(
            DAMAGE_SEVERITY.keys()
        )
    ].copy()

    if buildings.empty:
        return pd.Series(
            0.0,
            index=residential["_area_row"],
        )

    buildings["_severity"] = (
        buildings[BUILDING_DAMAGE_FIELD]
        .map(DAMAGE_SEVERITY)
    )

    buildings = buildings[
        buildings["_severity"].notna()
    ].copy()

    if buildings.empty:
        return pd.Series(
            0.0,
            index=residential["_area_row"],
        )

    buildings = buildings.to_crs(
        residential.crs
    )

    joined = gpd.sjoin(
        buildings,
        residential[
            ["_area_row", "geometry"]
        ],
        how="inner",
        predicate="within",
    )

    if joined.empty:
        return pd.Series(
            0.0,
            index=residential["_area_row"],
        )

    average_severity = (
        joined.groupby("_area_row")["_severity"]
        .mean()
    )

    average_severity = average_severity.reindex(
        residential["_area_row"],
        fill_value=0.0,
    )

    return _normalize_series(
        average_severity
    )


# =========================================================
# Debris Allocation
# =========================================================

def _calculate_debris_by_area(
    residential,
    debris,
):
    """
    Allocate debris proportionally to residential areas
    based on intersection-area share.

    This avoids counting the full debris value multiple
    times when a debris polygon intersects multiple areas.
    """

    residential = residential.copy().reset_index(
        drop=True
    )

    residential["_area_row"] = range(
        len(residential)
    )

    debris = debris.copy().reset_index(
        drop=True
    )

    debris["_debris_row"] = range(
        len(debris)
    )

    debris = debris[
        debris[DEBRIS_FIELD].notna()
        & (debris[DEBRIS_FIELD] >= 0)
    ].copy()

    if debris.empty:
        return pd.Series(
            0.0,
            index=residential["_area_row"],
        )

    debris["source_area"] = (
        debris.geometry.area
    )

    debris = debris[
        debris["source_area"] > 0
    ].copy()

    if debris.empty:
        return pd.Series(
            0.0,
            index=residential["_area_row"],
        )

    intersections = gpd.overlay(
        debris,
        residential[
            ["_area_row", "geometry"]
        ],
        how="intersection",
        keep_geom_type=False,
    )

    if intersections.empty:
        return pd.Series(
            0.0,
            index=residential["_area_row"],
        )

    intersections["intersection_area"] = (
        intersections.geometry.area
    )

    intersections = intersections[
        intersections["intersection_area"] > 0
    ].copy()

    if intersections.empty:
        return pd.Series(
            0.0,
            index=residential["_area_row"],
        )

    intersections["allocated_debris"] = (
        intersections[DEBRIS_FIELD]
        * intersections["intersection_area"]
        / intersections["source_area"]
    )

    debris_by_area = (
        intersections.groupby("_area_row")[
            "allocated_debris"
        ].sum()
    )

    return debris_by_area.reindex(
        residential["_area_row"],
        fill_value=0.0,
    )


def _calculate_debris_score(
    residential,
    debris,
):
    """
    Calculate normalized debris scores.
    """

    debris_by_area = _calculate_debris_by_area(
        residential,
        debris,
    )

    return _normalize_series(
        debris_by_area
    )


# =========================================================
# Population Exposure Score
# =========================================================

def _calculate_population_score(
    residential,
    population_data,
):
    """
    Calculate population exposure scores from the
    existing population exposure analysis.
    """

    residential = residential.copy().reset_index(
        drop=True
    )

    residential["_area_row"] = range(
        len(residential)
    )

    population_lookup = {}

    for item in population_data:

        osm_id = item.get(
            RESIDENTIAL_ID_FIELD
        )

        population = item.get(
            "estimated_population",
            0,
        )

        if osm_id is not None:
            population_lookup[osm_id] = (
                population or 0
            )

    population_values = (
        residential[RESIDENTIAL_ID_FIELD]
        .map(population_lookup)
        .fillna(0.0)
    )

    population_values.index = (
        residential["_area_row"]
    )

    return _normalize_series(
        population_values
    )


# =========================================================
# Critical Facilities Proximity Score
# =========================================================

def _calculate_facility_proximity_score(
    residential,
    facilities,
):
    """
    Calculate proximity scores based on the distance
    between residential area centroids and the nearest
    critical facility.

    Areas closer to facilities receive higher scores.
    """

    residential = residential.copy().reset_index(
        drop=True
    )

    residential["_area_row"] = range(
        len(residential)
    )

    facilities = facilities.copy().to_crs(
        residential.crs
    )

    residential_centroids = (
        residential.geometry.centroid
    )

    distances = []

    for centroid in residential_centroids:

        nearest_distance = (
            facilities.geometry
            .distance(centroid)
            .min()
        )

        distances.append(
            nearest_distance
        )

    distance_series = pd.Series(
        distances,
        index=residential["_area_row"],
        dtype=float,
    )

    return _normalize_inverse_series(
        distance_series
    )


# =========================================================
# Main Analysis
# =========================================================

def analyze_priority_scoring(
    repository_root: Path = PROJECT_ROOT,
) -> dict:
    """
    Perform multi-criteria priority scoring and ranking
    for Gaza residential areas.

    Criteria weights:
        Building damage: 40%
        Debris: 30%
        Population exposure: 20%
        Critical facilities proximity: 10%

    Final scores range from 0 to 100.

    Returns:
        dict containing:
            - summary
            - weights
            - priority_by_residential_area
    """

    repository_root = Path(
        repository_root
    )

    # -----------------------------------------------------
    # Load layers
    # -----------------------------------------------------

    residential = load_vector_layer(
        repository_root,
        RESIDENTIAL_LAYER,
    )

    buildings = load_vector_layer(
        repository_root,
        BUILDINGS_LAYER,
    )

    debris = load_vector_layer(
        repository_root,
        DEBRIS_LAYER,
    )

    facilities = load_vector_layer(
        repository_root,
        FACILITIES_LAYER,
    )

    # -----------------------------------------------------
    # Validate layers
    # -----------------------------------------------------

    _validate_layer(
        residential,
        RESIDENTIAL_LAYER,
    )

    _validate_layer(
        buildings,
        BUILDINGS_LAYER,
    )

    _validate_layer(
        debris,
        DEBRIS_LAYER,
    )

    _validate_layer(
        facilities,
        FACILITIES_LAYER,
    )

    _validate_required_fields(
        residential,
        [RESIDENTIAL_ID_FIELD],
        RESIDENTIAL_LAYER,
    )

    _validate_required_fields(
        buildings,
        [BUILDING_DAMAGE_FIELD],
        BUILDINGS_LAYER,
    )

    _validate_required_fields(
        debris,
        [DEBRIS_FIELD],
        DEBRIS_LAYER,
    )

    # -----------------------------------------------------
    # Reproject layers
    # -----------------------------------------------------

    residential = residential.to_crs(
        ANALYSIS_CRS
    )

    buildings = buildings.to_crs(
        ANALYSIS_CRS
    )

    debris = debris.to_crs(
        ANALYSIS_CRS
    )

    facilities = facilities.to_crs(
        ANALYSIS_CRS
    )

    residential = residential.copy().reset_index(
        drop=True
    )

    residential["_area_row"] = range(
        len(residential)
    )

    # -----------------------------------------------------
    # Population analysis
    # -----------------------------------------------------

    population_result = (
        analyze_population_exposure(
            repository_root
        )
    )

    population_data = (
        population_result.get(
            "population_by_residential_area",
            [],
        )
    )

    # -----------------------------------------------------
    # Calculate criterion scores
    # -----------------------------------------------------

    building_damage_score = (
        _calculate_building_damage_score(
            residential,
            buildings,
        )
    )

    debris_score = (
        _calculate_debris_score(
            residential,
            debris,
        )
    )

    population_score = (
        _calculate_population_score(
            residential,
            population_data,
        )
    )

    facility_proximity_score = (
        _calculate_facility_proximity_score(
            residential,
            facilities,
        )
    )

    # -----------------------------------------------------
    # Weighted final score
    # -----------------------------------------------------

    final_score = (
        building_damage_score
        * WEIGHTS["building_damage"]
        / 100
    ) + (
        debris_score
        * WEIGHTS["debris"]
        / 100
    ) + (
        population_score
        * WEIGHTS["population_exposure"]
        / 100
    ) + (
        facility_proximity_score
        * WEIGHTS[
            "critical_facilities_proximity"
        ]
        / 100
    )

    final_score = final_score.clip(
        0,
        100,
    )

    # -----------------------------------------------------
    # Prepare results
    # -----------------------------------------------------

    results = []

    for _, row in residential.iterrows():

        area_row = row["_area_row"]

        result = {
            "osm_id": row[
                RESIDENTIAL_ID_FIELD
            ],

            "name": row.get(
                "name",
                None,
            ),

            "building_damage_score": round(
                float(
                    building_damage_score.loc[
                        area_row
                    ]
                ),
                2,
            ),

            "debris_score": round(
                float(
                    debris_score.loc[
                        area_row
                    ]
                ),
                2,
            ),

            "population_score": round(
                float(
                    population_score.loc[
                        area_row
                    ]
                ),
                2,
            ),

            "population_exposure_score": round(
                float(
                    population_score.loc[
                        area_row
                    ]
                ),
                2,
            ),

            "facility_proximity_score": round(
                float(
                    facility_proximity_score.loc[
                        area_row
                    ]
                ),
                2,
            ),

            "critical_facility_score": round(
                float(
                    facility_proximity_score.loc[
                        area_row
                    ]
                ),
                2,
            ),

            "critical_facilities_proximity_score": round(
                float(
                    facility_proximity_score.loc[
                        area_row
                    ]
                ),
                2,
            ),

            "priority_score": round(
                float(
                    final_score.loc[
                        area_row
                    ]
                ),
                2,
            ),

            "final_priority_score": round(
                float(
                    final_score.loc[
                        area_row
                    ]
                ),
                2,
            ),
        }

        results.append(
            result
        )

    # -----------------------------------------------------
    # Ranking
    # -----------------------------------------------------

    results = sorted(
        results,
        key=lambda item: item[
            "priority_score"
        ],
        reverse=True,
    )

    for rank, result in enumerate(
        results,
        start=1,
    ):

        result["priority_rank"] = rank

    # -----------------------------------------------------
    # Summary
    # -----------------------------------------------------

    average_priority_score = (
        sum(
            item["priority_score"]
            for item in results
        ) / len(results)
        if results
        else 0.0
    )

    summary = {
        "total_residential_areas": len(
            results
        ),

        "weights": WEIGHTS.copy(),

        "score_scale": {
            "minimum": 0,
            "maximum": 100,
        },

        "ranking_order": (
            "Descending: highest priority first"
        ),

        "average_priority_score": round(
            average_priority_score,
            2,
        ),
    }

    return {
        "summary": summary,
        "weights": WEIGHTS.copy(),
        "priority_by_residential_area": results,
    }