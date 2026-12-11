"""Buffer and proximity analysis for RubbleLoop spatial layers.

All distance-based operations are performed in EPSG:32636 (meters).
Original stored layers are never modified.
"""

from math import isfinite
from numbers import Real
from pathlib import Path

import geopandas as gpd

from rubbleloop.data_access.spatial import load_vector_layer


METRIC_CRS = "EPSG:32636"


def _validate_distance(distance_m: Real) -> float:
    """Validate and return a positive finite distance in meters."""
    if isinstance(distance_m, bool) or not isinstance(distance_m, Real):
        raise ValueError("distance_m must be a numeric value in meters.")

    distance = float(distance_m)

    if not isfinite(distance) or distance <= 0:
        raise ValueError("distance_m must be finite and greater than zero.")

    return distance


def _validate_geodataframe(
    gdf: gpd.GeoDataFrame,
    layer_label: str,
) -> gpd.GeoDataFrame:
    """Validate a GeoDataFrame before spatial analysis."""
    if not isinstance(gdf, gpd.GeoDataFrame):
        raise TypeError(f"{layer_label} must be a GeoDataFrame.")

    if gdf.crs is None:
        raise ValueError(f"{layer_label} must have a defined CRS.")

    if gdf.empty:
        raise ValueError(f"{layer_label} contains no features.")

    if gdf.geometry.isna().any():
        raise ValueError(f"{layer_label} contains missing geometries.")

    if gdf.geometry.is_empty.any():
        raise ValueError(f"{layer_label} contains empty geometries.")

    if not gdf.geometry.is_valid.all():
        raise ValueError(f"{layer_label} contains invalid geometries.")

    return gdf


def _to_metric_crs(
    gdf: gpd.GeoDataFrame,
    layer_label: str,
) -> gpd.GeoDataFrame:
    """Validate a layer and reproject it to the metric analysis CRS."""
    validated = _validate_geodataframe(gdf, layer_label)

    try:
        return validated.to_crs(METRIC_CRS)
    except (ValueError, TypeError) as error:
        raise ValueError(
            f"Could not reproject {layer_label} to {METRIC_CRS}."
        ) from error


def load_analysis_layers(
    repository_root: str | Path,
    source_layer: str,
    target_layer: str,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Load approved source and target layers through the project data-access API."""
    source = load_vector_layer(repository_root, source_layer)
    target = load_vector_layer(repository_root, target_layer)

    source = _to_metric_crs(source, "source_layer")
    target = _to_metric_crs(target, "target_layer")

    return source, target


def create_buffer(
    gdf: gpd.GeoDataFrame,
    distance_m: Real,
) -> gpd.GeoDataFrame:
    """Create a buffer around each feature using a distance in meters.

    The returned GeoDataFrame is in EPSG:32636.
    The input GeoDataFrame is not modified.
    """
    distance = _validate_distance(distance_m)
    metric_gdf = _to_metric_crs(gdf, "input layer")

    result = metric_gdf.copy()
    result.geometry = metric_gdf.geometry.buffer(distance)

    return result


def find_features_within_distance(
    source: gpd.GeoDataFrame,
    target: gpd.GeoDataFrame,
    distance_m: Real,
) -> gpd.GeoDataFrame:
    """Return target features located within a distance of any source feature.

    Distance is measured in meters.
    Returned target geometries are in EPSG:32636.
    """
    distance = _validate_distance(distance_m)

    source_metric = _to_metric_crs(source, "source layer")
    target_metric = _to_metric_crs(target, "target layer")

    if target_metric.empty:
        return target_metric.copy()

    joined = gpd.sjoin(
        target_metric,
        source_metric,
        how="inner",
        predicate="dwithin",
        distance=distance,
    )

    matched_indices = joined.index.unique()

    return target_metric.loc[matched_indices].copy()


def calculate_proximity_statistics(
    source: gpd.GeoDataFrame,
    target: gpd.GeoDataFrame,
    distance_m: Real,
) -> gpd.GeoDataFrame:
    """Calculate the number of target features within a distance of each source.

    Adds a `nearby_count` column to the returned source GeoDataFrame.
    Distance is measured in meters.
    Returned geometries are in EPSG:32636.
    """
    distance = _validate_distance(distance_m)

    source_metric = _to_metric_crs(source, "source layer")
    target_metric = _to_metric_crs(target, "target layer")

    result = source_metric.copy().reset_index(drop=True)
    result["nearby_count"] = 0

    if target_metric.empty:
        return result

    source_metric = source_metric.reset_index(drop=True)
    target_metric = target_metric.reset_index(drop=True)

    joined = gpd.sjoin(
        source_metric,
        target_metric,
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

    result["nearby_count"] = counts

    return result