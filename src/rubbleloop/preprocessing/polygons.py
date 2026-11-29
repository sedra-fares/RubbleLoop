"""Shared polygon clipping for preprocessing."""

import geopandas as gpd
from shapely.geometry import MultiPolygon


def _polygon_parts(geometry):
    if geometry.geom_type == "Polygon" and not geometry.is_empty:
        yield geometry
    elif geometry.geom_type in {"MultiPolygon", "GeometryCollection"}:
        for part in geometry.geoms:
            yield from _polygon_parts(part)


def clip_polygons(features: gpd.GeoDataFrame, boundary: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Keep polygonal intersections and preserve each feature's source attributes."""
    clipped = gpd.clip(features, boundary, sort=True)
    clipped.geometry = clipped.geometry.map(lambda geom: MultiPolygon(list(_polygon_parts(geom))))
    return clipped.loc[~clipped.geometry.is_empty].copy()
