"""Population exposure analysis using WorldPop zonal statistics."""

from pathlib import Path

import geopandas as gpd
import numpy as np
from rasterio.features import geometry_mask

from rubbleloop.data_access.spatial import (
    get_population_info,
    load_vector_layer,
    read_population_window,
)


RESIDENTIAL_LAYER = "residential_areas_gaza"


def _validate_residential_zones(zones: gpd.GeoDataFrame) -> None:
    """Validate residential zones before calculating zonal statistics."""
    if not isinstance(zones, gpd.GeoDataFrame):
        raise TypeError("Residential zones must be a GeoDataFrame.")

    if zones.empty:
        raise ValueError("Residential zones layer is empty.")

    if zones.crs is None:
        raise ValueError("Residential zones must have a CRS.")

    required_columns = {"osm_id", "geometry"}
    missing_columns = required_columns - set(zones.columns)

    if missing_columns:
        raise ValueError(
            f"Residential zones are missing required columns: "
            f"{sorted(missing_columns)}"
        )

    if zones["osm_id"].isna().any():
        raise ValueError("Residential zones contain null osm_id values.")

    if zones["osm_id"].duplicated().any():
        raise ValueError("Residential zones contain duplicate osm_id values.")

    if zones.geometry.isna().any() or zones.geometry.is_empty.any():
        raise ValueError("Residential zones contain null or empty geometries.")

    if not zones.geometry.is_valid.all():
        raise ValueError("Residential zones contain invalid geometries.")

    if not zones.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        raise ValueError("Residential zones must be Polygon or MultiPolygon.")


def _calculate_zone_stats(
    geometry,
    repository_root: Path,
    raster_crs: str,
    all_touched: bool,
) -> dict:
    """Calculate population statistics for one zone."""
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


def analyze_population_exposure(repository_root: Path) -> dict:
    """
    Estimate population within residential zones using WorldPop zonal statistics.

    Pixel-center inclusion is the primary method. All-touched inclusion is
    calculated as a sensitivity comparison.

    Returns a summary dictionary with per-zone population estimates.
    """
    repository_root = Path(repository_root)

    zones = load_vector_layer(
        repository_root,
        RESIDENTIAL_LAYER,
        columns=["osm_id", "fclass", "name"],
    )

    _validate_residential_zones(zones)

    population_info = get_population_info(repository_root)
    raster_crs = population_info["crs"]

    zones = zones.to_crs(raster_crs)

    zone_results = []

    for _, zone in zones.iterrows():
        geometry = zone.geometry

        center_stats = _calculate_zone_stats(
            geometry=geometry,
            repository_root=repository_root,
            raster_crs=raster_crs,
            all_touched=False,
        )

        all_touched_stats = _calculate_zone_stats(
            geometry=geometry,
            repository_root=repository_root,
            raster_crs=raster_crs,
            all_touched=True,
        )

        zone_results.append(
            {
                "osm_id": zone["osm_id"],
                "name": zone.get("name"),
                "fclass": zone.get("fclass"),
                "estimated_population": center_stats[
                    "estimated_population"
                ],
                "valid_pixel_count": center_stats["valid_pixel_count"],
                "zero_population_pixel_count": center_stats[
                    "zero_population_pixel_count"
                ],
                "nodata_pixel_count": center_stats["nodata_pixel_count"],
                "all_touched_estimated_population": all_touched_stats[
                    "estimated_population"
                ],
                "all_touched_valid_pixel_count": all_touched_stats[
                    "valid_pixel_count"
                ],
            }
        )

    total_population = sum(
        result["estimated_population"] for result in zone_results
    )

    all_touched_total_population = sum(
        result["all_touched_estimated_population"]
        for result in zone_results
    )

    return {
        "layer": RESIDENTIAL_LAYER,
        "population_raster_crs": raster_crs,
        "zonal_method": "pixel_center",
        "sensitivity_method": "all_touched",
        "total_residential_zones": len(zone_results),
        "total_estimated_population": float(total_population),
        "all_touched_total_estimated_population": float(
            all_touched_total_population
        ),
        "population_by_residential_area": zone_results,
    }
