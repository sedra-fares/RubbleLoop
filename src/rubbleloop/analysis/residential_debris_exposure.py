"""Estimate debris exposure across residential areas.

Debris quantities are allocated proportionally by intersection area.
This assumes debris is uniformly distributed within each source cell.
Overlapping residential areas are handled so that source-cell debris
quantities are not double-counted.
"""

from pathlib import Path

import geopandas as gpd
import pandas as pd

from rubbleloop.data_access.spatial import load_vector_layer


DEBRIS_LAYER = "unep_debris_gaza"
DEBRIS_FIELD = "debris_0725"
RESIDENTIAL_LAYER = "residential_areas_gaza"
METRIC_CRS = "EPSG:32636"


def analyze_residential_debris_exposure(
    repository_root: str | Path,
) -> gpd.GeoDataFrame:
    """Calculate estimated debris exposure for each residential area."""

    debris = load_vector_layer(repository_root, DEBRIS_LAYER)
    residential = load_vector_layer(repository_root, RESIDENTIAL_LAYER)

    if DEBRIS_FIELD not in debris.columns:
        raise ValueError(f"Missing debris field: {DEBRIS_FIELD}")

    if "osm_id" not in residential.columns:
        raise ValueError("Missing residential field: osm_id")

    if debris.crs is None or residential.crs is None:
        raise ValueError("Both layers must have a defined CRS")

    if debris.empty:
        raise ValueError("Debris layer is empty")

    if residential.empty:
        raise ValueError("Residential layer is empty")

    debris = debris.to_crs(METRIC_CRS).copy()
    residential = residential.to_crs(METRIC_CRS).copy()

    debris["_debris_row"] = range(len(debris))
    residential["_residential_row"] = range(len(residential))

    # Keep only finite, non-negative debris estimates and valid geometries.
    debris_values = pd.to_numeric(debris[DEBRIS_FIELD], errors="coerce")
    valid_values = debris_values.notna() & (debris_values >= 0)
    valid_values &= debris_values.map(lambda value: pd.notna(value) and abs(value) != float("inf"))

    debris = debris.loc[valid_values].copy()
    debris[DEBRIS_FIELD] = debris_values.loc[valid_values]

    debris = debris.loc[
        debris.geometry.notna()
        & ~debris.geometry.is_empty
        & debris.geometry.is_valid
    ].copy()

    residential = residential.loc[
        residential.geometry.notna()
        & ~residential.geometry.is_empty
        & residential.geometry.is_valid
    ].copy()

    residential = residential.loc[residential.geometry.area > 0].copy()
    debris = debris.loc[debris.geometry.area > 0].copy()

    if residential.empty:
        raise ValueError("No valid residential geometries remain")

    # Build a union to calculate the unique residential-covered area
    # inside each debris source cell.
    residential_union = residential.geometry.union_all()

    intersections = gpd.overlay(
        debris[["_debris_row", DEBRIS_FIELD, "geometry"]],
        residential[["_residential_row", "geometry"]],
        how="intersection",
        keep_geom_type=False,
    )

    intersections = intersections.loc[
        intersections.geometry.notna()
        & ~intersections.geometry.is_empty
    ].copy()

    intersections["_intersection_area"] = intersections.geometry.area
    intersections = intersections.loc[
        intersections["_intersection_area"] > 0
    ].copy()

    residential["allocated_debris_tonnes"] = 0.0
    residential["debris_cell_count"] = 0

    if not intersections.empty:
        # Count each intersecting source cell once per residential area.
        cell_counts = (
            intersections.groupby("_residential_row")["_debris_row"]
            .nunique()
        )

        residential["debris_cell_count"] = (
            residential["_residential_row"]
            .map(cell_counts)
            .fillna(0)
            .astype(int)
        )

        debris_lookup = debris.set_index("_debris_row")

        allocated = {}

        # Allocate each source cell's debris quantity using its unique
        # residential-covered area, preventing double-counting.
        for debris_row, group in intersections.groupby("_debris_row"):
            source = debris_lookup.loc[debris_row]
            source_area = float(source.geometry.area)

            if source_area <= 0:
                continue

            unique_covered_area = float(
                source.geometry.intersection(residential_union).area
            )

            if unique_covered_area <= 0:
                continue

            source_quantity = float(source[DEBRIS_FIELD])
            quantity_in_residential_areas = (
                source_quantity * unique_covered_area / source_area
            )

            # Split the unique allocated quantity between residential
            # areas proportionally to their intersection areas.
            total_intersection_area = float(group["_intersection_area"].sum())

            if total_intersection_area <= 0:
                continue

            for _, intersection in group.iterrows():
                residential_row = int(intersection["_residential_row"])
                share = (
                    float(intersection["_intersection_area"])
                    / total_intersection_area
                )

                allocated[residential_row] = (
                    allocated.get(residential_row, 0.0)
                    + quantity_in_residential_areas * share
                )

        residential["allocated_debris_tonnes"] = (
            residential["_residential_row"]
            .map(allocated)
            .fillna(0.0)
        )

    residential["residential_area_km2"] = residential.geometry.area / 1_000_000

    residential["debris_tonnes_per_km2"] = (
        residential["allocated_debris_tonnes"]
        / residential["residential_area_km2"]
    )

    result_columns = [
        column
        for column in [
            "osm_id",
            "name",
            "residential_area_km2",
            "allocated_debris_tonnes",
            "debris_tonnes_per_km2",
            "debris_cell_count",
            "geometry",
        ]
        if column in residential.columns
    ]

    return residential[result_columns].reset_index(drop=True)
