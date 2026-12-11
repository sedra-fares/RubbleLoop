"""Road proximity and damage analysis for RubbleLoop."""

from pathlib import Path
from numbers import Real
from math import isfinite

import geopandas as gpd
import pandas as pd

from rubbleloop.data_access.spatial import load_vector_layer


ROADS_LAYER = "unosat_roads_gaza"
BUILDINGS_LAYER = "unosat_buildings_gaza"
METRIC_CRS = "EPSG:32636"

ROAD_TYPE_FIELD = "RoadType"
ROAD_DAMAGE_FIELD = "DamageStatus"
ROAD_LENGTH_FIELD = "Length_m"
BUILDING_DAMAGE_FIELD = "Main_Damage_Site_Class_13"


def _validate_distance(distance_m: Real) -> float:
    """Validate a positive finite distance in meters."""
    if isinstance(distance_m, bool) or not isinstance(distance_m, Real):
        raise ValueError("distance_m must be numeric.")

    distance = float(distance_m)

    if not isfinite(distance) or distance <= 0:
        raise ValueError("distance_m must be finite and greater than zero.")

    return distance


def _validate_layer(
    gdf: gpd.GeoDataFrame,
    layer_name: str,
) -> gpd.GeoDataFrame:
    """Validate a spatial layer."""
    if not isinstance(gdf, gpd.GeoDataFrame):
        raise TypeError(f"{layer_name} must be a GeoDataFrame.")

    if gdf.crs is None:
        raise ValueError(f"{layer_name} must have a defined CRS.")

    if gdf.empty:
        raise ValueError(f"{layer_name} contains no features.")

    if gdf.geometry.isna().any():
        raise ValueError(f"{layer_name} contains missing geometries.")

    if gdf.geometry.is_empty.any():
        raise ValueError(f"{layer_name} contains empty geometries.")

    if not gdf.geometry.is_valid.all():
        raise ValueError(f"{layer_name} contains invalid geometries.")

    return gdf


def _to_metric_crs(
    gdf: gpd.GeoDataFrame,
    layer_name: str,
) -> gpd.GeoDataFrame:
    """Validate and reproject a layer to the metric CRS."""
    validated = _validate_layer(gdf, layer_name)

    try:
        return validated.to_crs(METRIC_CRS)
    except (ValueError, TypeError) as error:
        raise ValueError(
            f"Could not reproject {layer_name} to {METRIC_CRS}."
        ) from error


def load_road_and_building_layers(
    repository_root: str | Path,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Load approved road and building layers."""
    roads = load_vector_layer(
        repository_root,
        ROADS_LAYER,
        columns=[
            ROAD_TYPE_FIELD,
            ROAD_DAMAGE_FIELD,
            ROAD_LENGTH_FIELD,
        ],
    )

    buildings = load_vector_layer(
        repository_root,
        BUILDINGS_LAYER,
        columns=[
            BUILDING_DAMAGE_FIELD,
        ],
    )

    roads = _to_metric_crs(roads, "roads layer")
    buildings = _to_metric_crs(buildings, "buildings layer")

    return roads, buildings


def analyze_road_proximity_damage(
    roads: gpd.GeoDataFrame,
    buildings: gpd.GeoDataFrame,
    distance_m: Real,
) -> gpd.GeoDataFrame:
    """Analyze road length, damage codes, and nearby building counts.

    Adds:
    - road_length_m: geometry-derived road length in meters
    - nearby_building_count: number of buildings within distance_m
    - road_type: road classification
    - road_damage_code: original road damage code

    All returned geometries use EPSG:32636.
    Input layers are not modified.
    """
    distance = _validate_distance(distance_m)

    roads_metric = _to_metric_crs(roads, "roads layer")
    buildings_metric = _to_metric_crs(buildings, "buildings layer")

    required_road_fields = {
        ROAD_TYPE_FIELD,
        ROAD_DAMAGE_FIELD,
    }
    missing_road_fields = required_road_fields - set(roads_metric.columns)

    if missing_road_fields:
        raise ValueError(
            f"Road layer is missing required fields: "
            f"{sorted(missing_road_fields)}"
        )

    if BUILDING_DAMAGE_FIELD not in buildings_metric.columns:
        raise ValueError(
            f"Building layer is missing required field: "
            f"{BUILDING_DAMAGE_FIELD}"
        )

    result = roads_metric.copy().reset_index(drop=True)

    result["road_length_m"] = result.geometry.length
    result["road_type"] = result[ROAD_TYPE_FIELD]
    result["road_damage_code"] = result[ROAD_DAMAGE_FIELD]
    result["nearby_building_count"] = 0

    if buildings_metric.empty:
        return result

    roads_for_join = result[["geometry"]].copy()
    buildings_for_join = buildings_metric[
        [BUILDING_DAMAGE_FIELD, "geometry"]
    ].copy().reset_index(drop=True)

    joined = gpd.sjoin(
        roads_for_join,
        buildings_for_join,
        how="left",
        predicate="dwithin",
        distance=distance,
    )

    counts = (
        joined.groupby(level=0)["index_right"]
        .count()
        .reindex(result.index, fill_value=0)
        .astype(int)
    )

    result["nearby_building_count"] = counts

    return result


def summarize_road_damage(
    road_analysis: gpd.GeoDataFrame,
) -> dict:
    """Summarize road length by road type and damage code."""
    if not isinstance(road_analysis, gpd.GeoDataFrame):
        raise TypeError("road_analysis must be a GeoDataFrame.")

    required_fields = {
        "road_type",
        "road_damage_code",
        "road_length_m",
        "nearby_building_count",
    }

    missing_fields = required_fields - set(road_analysis.columns)

    if missing_fields:
        raise ValueError(
            f"Road analysis is missing fields: {sorted(missing_fields)}"
        )

    by_road_type = (
        road_analysis.groupby("road_type", dropna=False)
        .agg(
            road_count=("road_length_m", "count"),
            total_length_m=("road_length_m", "sum"),
            nearby_buildings=("nearby_building_count", "sum"),
        )
        .reset_index()
    )

    by_damage_code = (
        road_analysis.groupby("road_damage_code", dropna=False)
        .agg(
            road_count=("road_length_m", "count"),
            total_length_m=("road_length_m", "sum"),
            nearby_buildings=("nearby_building_count", "sum"),
        )
        .reset_index()
    )

    return {
        "total_road_segments": int(len(road_analysis)),
        "total_road_length_m": float(
            road_analysis["road_length_m"].sum()
        ),
        "total_nearby_buildings": int(
            road_analysis["nearby_building_count"].sum()
        ),
        "by_road_type": by_road_type.to_dict(orient="records"),
        "by_damage_code": by_damage_code.to_dict(orient="records"),
    }