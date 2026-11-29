"""Synthetic tests for clipping and validating OSM building footprints."""

import geopandas as gpd
import pytest
from pyproj import CRS
from shapely.geometry import MultiPolygon, box

from rubbleloop.preprocessing.osm_buildings import clip_buildings, validate_buildings

CRS84 = CRS.from_user_input("OGC:CRS84")


def test_clip_keeps_polygon_components_and_preserves_attributes():
    mask = box(0, 0, 4, 4)
    boundary = gpd.GeoDataFrame(geometry=[mask], crs=CRS84)
    buildings = gpd.GeoDataFrame(
        {"osm_id": ["mixed", "touch", "outside"], "name": [None, "Touch", "Outside"]},
        geometry=[
            MultiPolygon([box(-1, 1, 1, 2), box(4, 2, 5, 3)]),
            box(4, 0, 5, 1),
            box(5, 5, 6, 6),
        ],
        crs=CRS84,
    )
    result = clip_buildings(buildings, boundary)
    validate_buildings(result, mask, CRS84)
    assert result["osm_id"].tolist() == ["mixed"]
    assert result["name"].isna().all()
    assert result.geometry.iloc[0].equals(box(0, 1, 1, 2))


@pytest.mark.parametrize(
    ("geometry", "crs", "message"),
    [
        (MultiPolygon([box(-1, 0, 1, 1)]), CRS84, "extend outside"),
        (MultiPolygon([box(0, 0, 1, 1)]), "EPSG:3857", "Expected buildings CRS"),
        (MultiPolygon([box(0, 0, 1, 1), box(0.5, 0, 1.5, 1)]), CRS84, "valid MultiPolygon"),
    ],
)
def test_validation_rejects_bad_output(geometry, crs, message):
    buildings = gpd.GeoDataFrame(geometry=[geometry], crs=crs)
    with pytest.raises(ValueError, match=message):
        validate_buildings(buildings, box(0, 0, 4, 4), CRS84)
