
"""Estimate population living near debris using WorldPop zonal statistics."""

from numbers import Real
from pathlib import Path

import geopandas as gpd
import numpy as np
from rasterio.features import geometry_mask

from rubbleloop.data_access.spatial import (
    get_population_info,
    load_vector_layer,
    read_population_window,
)


DEBRIS_LAYER = "unep_debris_gaza"
DEBRIS_FIELD = "debris_0725"
METRIC_CRS = "EPSG:32636"
DEFAULT_DISTANCE_M = 100


def _validate_distance(distance_m: Real) -> None:
    """Validate the buffer distance in meters."""
    if (
        isinstance(distance_m, bool)
        or not isinstance(distance_m, Real)
        or not np.isfinite(distance_m)
        or distance_m <= 0
    ):
        raise ValueError("Distance must be a positive finite number.")


def _validate_debris(debris: gpd.GeoDataFrame) -> None:
    """Validate the debris layer before analysis."""
    if not isinstance(debris, gpd.GeoDataFrame):
        raise TypeError("Debris layer must be a GeoDataFrame.")

    if debris.empty:
        raise ValueError("Debris layer is empty.")

    if debris.crs is None:
        raise ValueError("Debris layer must have a CRS.")

    required_columns = {DEBRIS_FIELD, "geometry"}
    missing_columns = required_columns - set(debris.columns)

    if missing_columns:
        raise ValueError(
            f"Debris layer is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    if debris.geometry.isna().any() or debris.geometry.is_empty.any():
        raise ValueError("Debris layer contains null or empty geometries.")

    if not debris.geometry.is_valid.all():
        raise ValueError("Debris layer contains invalid geometries.")

    if not debris.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        raise ValueError("Debris geometries must be Polygon or MultiPolygon.")


def _calculate_population_stats(
    geometry,
    repository_root: Path,
    raster_crs,
    all_touched: bool,
) -> dict:
    """Calculate population statistics inside the exposure zone."""
    values, valid_mask, window_transform = read_population_window(
        repository_root,
        geometry.bounds,
        bounds_crs=raster_crs,
    )

    if values.size == 0:
        return {
            "estimated_population": 0.0,
            "valid_pixel_count": 0,
            "zero_population_pixel_count": 0,
            "nodata_pixel_count": 0,
        }

    zone_mask = geometry_mask(
        [geometry],
        out_shape=values.shape,
        transform=window_transform,
        all_touched=all_touched,
        invert=True,
    )

    selected_valid = zone_mask & valid_mask & np.isfinite(values)
    selected_nodata = zone_mask & (~valid_mask | ~np.isfinite(values))

    population_values = values[selected_valid]

    if np.any(population_values < 0):
        raise ValueError("Population raster contains negative valid values.")

    return {
        "estimated_population": float(
            np.sum(population_values, dtype=np.float64)
        ),
        "valid_pixel_count": int(np.count_nonzero(selected_valid)),
        "zero_population_pixel_count": int(
            np.count_nonzero(selected_valid & (values == 0))
        ),
        "nodata_pixel_count": int(np.count_nonzero(selected_nodata)),
    }


def analyze_population_near_debris(
    repository_root: str | Path,
    distance_m: Real = DEFAULT_DISTANCE_M,
) -> gpd.GeoDataFrame:
    """
    Estimate population within a configurable distance of known debris cells.

    Positive debris cells are buffered in a metric CRS. Their overlapping
    buffers are dissolved into one exposure zone to avoid double counting.

    Pixel-center inclusion is the primary population estimate. All-touched
    inclusion is provided as a sensitivity comparison.

    Returns a one-row GeoDataFrame containing the exposure geometry and
    population statistics.
    """
    repository_root = Path(repository_root)
    _validate_distance(distance_m)

    debris = load_vector_layer(repository_root, DEBRIS_LAYER)
    _validate_debris(debris)

    # Keep only debris cells with a known positive quantity.
    known_positive = debris.loc[
        debris[DEBRIS_FIELD].notna() & (debris[DEBRIS_FIELD] > 0)
    ].copy()

    if known_positive.empty:
        raise ValueError("Debris layer contains no known positive debris cells.")

    # Buffer in a projected CRS where distance is measured in meters.
    metric_debris = known_positive.to_crs(METRIC_CRS)
    buffered = metric_debris.geometry.buffer(float(distance_m))

    # Dissolve overlapping buffers to prevent duplicate population counting.
    exposure_geometry = buffered.union_all()

    if exposure_geometry.is_empty or not exposure_geometry.is_valid:
        raise ValueError("Generated exposure zone is empty or invalid.")

    population_info = get_population_info(repository_root)
    raster_crs = population_info["crs"]

    # Convert exposure geometry into the WorldPop raster CRS.
    raster_geometry = gpd.GeoSeries(
        [exposure_geometry],
        crs=METRIC_CRS,
    ).to_crs(raster_crs).iloc[0]

    center_stats = _calculate_population_stats(
        geometry=raster_geometry,
        repository_root=repository_root,
        raster_crs=raster_crs,
        all_touched=False,
    )

    all_touched_stats = _calculate_population_stats(
        geometry=raster_geometry,
        repository_root=repository_root,
        raster_crs=raster_crs,
        all_touched=True,
    )

    result = gpd.GeoDataFrame(
        {
            "layer": [DEBRIS_LAYER],
            "distance_m": [float(distance_m)],
            "debris_cells": [int(len(known_positive))],
            "buffered_area_km2": [
                float(exposure_geometry.area / 1_000_000)
            ],
            "estimated_population": [
                center_stats["estimated_population"]
            ],
            "valid_pixel_count": [
                center_stats["valid_pixel_count"]
            ],
            "zero_population_pixel_count": [
                center_stats["zero_population_pixel_count"]
            ],
            "nodata_pixel_count": [
                center_stats["nodata_pixel_count"]
            ],
            "all_touched_estimated_population": [
                all_touched_stats["estimated_population"]
            ],
            "all_touched_valid_pixel_count": [
                all_touched_stats["valid_pixel_count"]
            ],
        },
        geometry=[exposure_geometry],
        crs=METRIC_CRS,
    )

    return result
