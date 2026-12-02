"""Test explicit land-use selection and the residential GeoPackage round-trip."""

from pathlib import Path

import geopandas as gpd
import pytest
from pyproj import CRS
from shapely.geometry import MultiPolygon, box

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.residential_areas import (
    prepare_residential_areas,
    select_residential,
    validate_residential,
)

CRS84 = CRS.from_user_input("OGC:CRS84")


def test_selection_does_not_infer_residential_from_building_classification():
    frame = gpd.GeoDataFrame(
        {"fclass": ["residential", "building", "industrial", None, ""],
         "type": [None, "residential", None, None, None]},
        geometry=[box(0, 0, 1, 1)] * 5,
        crs=CRS84,
    )
    assert select_residential(frame).index.tolist() == [0]


def test_validation_rejects_nonresidential_or_outside_geometry():
    inside = gpd.GeoDataFrame(
        {"fclass": ["industrial"]}, geometry=[MultiPolygon([box(0, 0, 1, 1)])], crs=CRS84
    )
    with pytest.raises(ValueError, match="another land-use class"):
        validate_residential(inside, box(0, 0, 2, 2), CRS84)
    with pytest.raises(ValueError, match="extend outside"):
        validate_residential(inside.assign(fclass="residential"), box(0.1, 0, 2, 2), CRS84)


def test_round_trip_clips_preserves_attributes_and_keeps_sibling_layer(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    original = Path(__file__).resolve().parents[1] / "config"
    for name in ("datasets.yaml", "preprocessing.yaml"):
        (config_dir / name).write_bytes((original / name).read_bytes())
    config = load_configuration(tmp_path)
    osm = config.datasets["osm"]
    layer = osm["layers"]["residential_landuse"]
    osm["raw_path"].parent.mkdir(parents=True)
    source = gpd.GeoDataFrame(
        {"osm_id": ["a", "b", "c"], "code": [1, 2, 1],
         "fclass": ["residential", "industrial", "residential"], "name": [None, "Factory", "Other"]},
        geometry=[box(33.9, 31, 34.1, 31.1), box(34, 31, 34.1, 31.1), box(35, 31, 35.1, 31.1)],
        crs=CRS84,
    )
    source.to_file(osm["raw_path"], layer=layer["source_layer"], index=False)
    output = config.python_outputs["vector_path"]
    output.parent.mkdir(parents=True)
    boundary = gpd.GeoDataFrame({"adm1_pcode": ["PS02"]}, geometry=[box(34, 31, 34.2, 31.2)], crs=CRS84)
    boundary.to_file(output, layer="gaza_boundary", index=False)

    stats = prepare_residential_areas(tmp_path)
    assert stats["Python residential polygons"] == stats["Partially clipped polygons"] == 1
    assert stats["Matching geometries"] == 0
    assert stats["Matching reference attributes"] == 1
    saved = gpd.read_file(output, layer=layer["output_layer"])
    assert saved["osm_id"].tolist() == ["a"] and saved["name"].isna().all()
    assert saved.geometry.iloc[0].equals(box(34, 31, 34.1, 31.1))
    assert stats["Total residential union area (km²)"] == pytest.approx(
        saved.to_crs(32636).geometry.area.iloc[0] / 1e6
    )
    assert gpd.read_file(output, layer="gaza_boundary").adm1_pcode.tolist() == ["PS02"]
