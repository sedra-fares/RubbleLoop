
"""Debris quantity aggregated by Gaza localities and neighborhoods."""

from pathlib import Path

import geopandas as gpd
import pandas as pd

from rubbleloop.data_access.spatial import load_vector_layer


DEBRIS_LAYER = "unep_debris_gaza"
DEBRIS_FIELD = "debris_0725"

LOCALITIES_PATH = "data/supplementary/gaza_localities.gpkg"
LOCALITIES_LAYER = "gaza_localities"
LOCALITY_CODE_FIELD = "locality_code"
LOCALITY_NAME_FIELD = "NAMEEN"

NEIGHBORHOODS_PATH = "data/supplementary/gaza_neighborhoods.gpkg"
NEIGHBORHOODS_LAYER = "gaza_neighborhoods"
NEIGHBORHOOD_CODE_FIELD = "neighborhood_code"
NEIGHBORHOOD_NAME_FIELD = "Neighbourh"

METRIC_CRS = "EPSG:32636"


def _validate_layer(layer, layer_name):
    """Validate that a loaded spatial layer is usable."""
    if not isinstance(layer, gpd.GeoDataFrame):
        raise TypeError(f"{layer_name} must be a GeoDataFrame")

    if layer.crs is None:
        raise ValueError(f"{layer_name} has no CRS")

    if layer.empty:
        raise ValueError(f"{layer_name} is empty")

    if layer.geometry.isna().any():
        raise ValueError(f"{layer_name} contains missing geometries")

    if layer.geometry.is_empty.any():
        raise ValueError(f"{layer_name} contains empty geometries")

    if not layer.geometry.is_valid.all():
        raise ValueError(f"{layer_name} contains invalid geometries")


def _aggregate_debris(debris, areas, code_field, name_field):
    """Distribute debris quantities by the area of spatial intersection."""
    debris = debris.copy()
    areas = areas.copy()

    debris["_debris_row"] = range(len(debris))
    debris["_debris_area_m2"] = debris.geometry.area

    areas["_area_row"] = range(len(areas))
    areas["_area_m2"] = areas.geometry.area

    intersections = gpd.overlay(
        debris,
        areas[[code_field, name_field, "_area_row", "geometry"]],
        how="intersection",
        keep_geom_type=True,
    )

    intersections["_intersection_m2"] = intersections.geometry.area

    intersections = intersections[
        intersections["_intersection_m2"] > 0
    ].copy()

    intersections["_allocated_tonnes"] = (
        intersections[DEBRIS_FIELD]
        * intersections["_intersection_m2"]
        / intersections["_debris_area_m2"]
    )

    grouped = (
        intersections.groupby([code_field, name_field], dropna=False)
        .agg(
            debris_tonnes=("_allocated_tonnes", "sum"),
            intersecting_debris_cells=("_debris_row", "nunique"),
            debris_intersection_area_m2=("_intersection_m2", "sum"),
        )
        .reset_index()
    )

    # Include areas with no intersecting debris.
    result = areas[[code_field, name_field, "_area_m2"]].merge(
        grouped,
        on=[code_field, name_field],
        how="left",
    )

    result["debris_tonnes"] = result["debris_tonnes"].fillna(0.0)
    result["intersecting_debris_cells"] = (
        result["intersecting_debris_cells"].fillna(0).astype(int)
    )
    result["debris_intersection_area_m2"] = (
        result["debris_intersection_area_m2"].fillna(0.0)
    )

    result["debris_tonnes_per_km2"] = (
        result["debris_tonnes"] / (result["_area_m2"] / 1_000_000)
    ).replace([float("inf"), -float("inf")], 0.0).fillna(0.0)

    return [
        {
            code_field: str(row[code_field]),
            name_field: str(row[name_field]),
            "area_km2": float(row["_area_m2"] / 1_000_000),
            "debris_tonnes": float(row["debris_tonnes"]),
            "intersecting_debris_cells": int(
                row["intersecting_debris_cells"]
            ),
            "debris_intersection_area_m2": float(
                row["debris_intersection_area_m2"]
            ),
            "debris_tonnes_per_km2": float(
                row["debris_tonnes_per_km2"]
            ),
        }
        for _, row in result.iterrows()
    ]


def analyze_debris_quantity_by_locality_neighborhood(
    repository_root: str | Path,
) -> dict:
    """Aggregate estimated debris quantities by locality and neighborhood."""
    root = Path(repository_root)

    debris = load_vector_layer(
        root,
        DEBRIS_LAYER,
        columns=[DEBRIS_FIELD],
    )

    localities = gpd.read_file(
        root / LOCALITIES_PATH,
        layer=LOCALITIES_LAYER,
    )

    neighborhoods = gpd.read_file(
        root / NEIGHBORHOODS_PATH,
        layer=NEIGHBORHOODS_LAYER,
    )

    _validate_layer(debris, DEBRIS_LAYER)
    _validate_layer(localities, LOCALITIES_LAYER)
    _validate_layer(neighborhoods, NEIGHBORHOODS_LAYER)

    if DEBRIS_FIELD not in debris.columns:
        raise ValueError(f"Debris layer is missing {DEBRIS_FIELD}")

    for layer, code_field, name_field, layer_name in [
        (
            localities,
            LOCALITY_CODE_FIELD,
            LOCALITY_NAME_FIELD,
            LOCALITIES_LAYER,
        ),
        (
            neighborhoods,
            NEIGHBORHOOD_CODE_FIELD,
            NEIGHBORHOOD_NAME_FIELD,
            NEIGHBORHOODS_LAYER,
        ),
    ]:
        missing = {code_field, name_field} - set(layer.columns)
        if missing:
            raise ValueError(
                f"{layer_name} is missing required fields: {sorted(missing)}"
            )

        if layer[code_field].isna().any():
            raise ValueError(f"{layer_name} contains missing codes")

        if layer[code_field].duplicated().any():
            raise ValueError(f"{layer_name} contains duplicate codes")

    if debris[DEBRIS_FIELD].dropna().lt(0).any():
        raise ValueError("Debris quantities must not be negative")

    debris = debris[debris[DEBRIS_FIELD].notna()].copy()

    if debris.empty:
        raise ValueError("Debris layer contains no known quantities")

    debris_metric = debris.to_crs(METRIC_CRS)
    localities_metric = localities.to_crs(METRIC_CRS)
    neighborhoods_metric = neighborhoods.to_crs(METRIC_CRS)

    locality_results = _aggregate_debris(
        debris_metric,
        localities_metric,
        LOCALITY_CODE_FIELD,
        LOCALITY_NAME_FIELD,
    )

    neighborhood_results = _aggregate_debris(
        debris_metric,
        neighborhoods_metric,
        NEIGHBORHOOD_CODE_FIELD,
        NEIGHBORHOOD_NAME_FIELD,
    )

    return {
        "debris_layer": DEBRIS_LAYER,
        "crs": METRIC_CRS,
        "total_known_debris_tonnes": float(
            debris[DEBRIS_FIELD].sum()
        ),
        "locality_count": int(len(locality_results)),
        "neighborhood_count": int(len(neighborhood_results)),
        "debris_by_locality": locality_results,
        "debris_by_neighborhood": neighborhood_results,
    }
