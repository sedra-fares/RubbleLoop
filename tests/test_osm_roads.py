"""Focused synthetic tests for OSM road clipping and comparison."""

import geopandas as gpd
import pytest
from pyproj import CRS
from shapely.geometry import LineString, box

from rubbleloop.preprocessing.osm_roads import clip_roads, compare_reference, validate_roads

CRS84 = CRS.from_user_input("OGC:CRS84")


def test_clip_preserves_attributes_and_discards_point_only_touches():
    boundary = gpd.GeoDataFrame(geometry=[box(0, 0, 2, 2)], crs=CRS84)
    roads = gpd.GeoDataFrame(
        {"osm_id": ["cross", "touch", "outside"], "name": [None, "Corner", "Outside"]},
        geometry=[
            LineString([(-1, 1), (3, 1)]),
            LineString([(-1, 1), (0, 0)]),
            LineString([(3, 3), (4, 4)]),
        ],
        crs=CRS84,
    )
    result = clip_roads(roads, boundary)
    validate_roads(result, boundary.geometry.iloc[0], CRS84)
    assert result["osm_id"].tolist() == ["cross"]
    assert result["name"].isna().all()
    assert result.geometry.iloc[0].geom_type == "MultiLineString"
    assert result.geometry.iloc[0].equals(LineString([(0, 1), (2, 1)]))


def test_coverage_validation_rejects_unclipped_road():
    roads = gpd.GeoDataFrame(geometry=[LineString([(0, 0), (3, 0)])], crs=CRS84)
    with pytest.raises(ValueError, match="extend outside"):
        validate_roads(roads, box(0, 0, 2, 2), CRS84)


def test_reference_comparison_reports_differences():
    geometry = LineString([(0, 0), (1, 0)])
    roads = gpd.GeoDataFrame(
        {"osm_id": ["a", "b"], "name": [None, "Python"]},
        geometry=[geometry, geometry],
        crs=CRS84,
    )
    reference = roads.assign(osm_id=["a", "c"], name=[None, "QGIS"])
    assert compare_reference(roads, reference) == {
        "Python-only IDs": 1,
        "QGIS-only IDs": 1,
        "Matching geometries": 1,
        "Matching reference attributes": 1,
    }
