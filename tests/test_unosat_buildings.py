"""Synthetic checks for filtering, preserving and comparing UNOSAT PointZ data."""

from pathlib import Path

import geopandas as gpd
import pytest
from pyogrio import read_info
from shapely.geometry import Point, box

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.unosat_buildings import (
    DAMAGE_CLASS_FIELD,
    compare_damage_points,
    filter_damage_points,
    prepare_unosat_buildings,
)


def damage_sites():
    return gpd.GeoDataFrame(
        {"OBJECTID": [10, 20, 30], "SiteID": [0, 0, 0],
         DAMAGE_CLASS_FIELD: [1, None, 11], "Notes": ["sample", None, None]},
        geometry=[Point(0.5, 0.5, -3.25), Point(1, 0.5, 2.5), Point(2, 2, 5)],
        crs="EPSG:9707",
    )


def test_filter_includes_boundary_and_preserves_attributes_and_xyz():
    points = damage_sites()
    boundary = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1)], crs="EPSG:4326")
    result = filter_damage_points(points, boundary)
    assert result["OBJECTID"].tolist() == [10, 20]
    assert result["SiteID"].tolist() == [0, 0]
    assert result[DAMAGE_CLASS_FIELD].isna().tolist() == [False, True]
    assert result["Notes"].isna().tolist() == [False, True]
    assert result.geometry.z.tolist() == [-3.25, 2.5]
    assert result.crs.to_epsg() == 9707


def test_rejects_2d_points_and_wrong_vertical_crs():
    points = damage_sites()
    boundary = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1)], crs="EPSG:4326")
    with pytest.raises(ValueError, match="finite XYZ"):
        filter_damage_points(points.set_geometry(points.geometry.force_2d()), boundary)
    with pytest.raises(ValueError, match="EPSG:9707"):
        filter_damage_points(points.set_crs(4326, allow_override=True), boundary)


def test_comparison_distinguishes_z_and_attribute_differences():
    source = damage_sites()
    reference = source.iloc[[1, 0]].copy()
    reference.loc[1, "geometry"] = Point(1, 0.5, 10)
    reference.loc[0, DAMAGE_CLASS_FIELD] = 4
    assert compare_damage_points(source, reference) == {
        "Output-only IDs": 1, "Reference-only IDs": 0,
        "Matching XY": 2, "Matching Z": 1,
        "Matching shared attributes": 1, "Unshared attribute fields": 0,
    }


def test_round_trip_preserves_sibling_layer_and_null_class(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    original = Path(__file__).resolve().parents[1] / "config"
    registry = (original / "datasets.yaml").read_text().replace(
        "data/raw/unosat_buildings/UNOSAT_GazaStrip_CDA_08July2025.gdb",
        "data/raw/sample.gpkg",
    )
    (config_dir / "datasets.yaml").write_text(registry)
    (config_dir / "preprocessing.yaml").write_bytes((original / "preprocessing.yaml").read_bytes())
    config = load_configuration(tmp_path)
    dataset = config.datasets["unosat_buildings"]
    layer = dataset["layers"]["building_damage"]
    source = damage_sites().drop(columns="OBJECTID").astype({DAMAGE_CLASS_FIELD: "Int16"})
    dataset["raw_path"].parent.mkdir(parents=True)
    source.to_file(dataset["raw_path"], layer=layer["source_layer"], index=False)
    output = config.python_outputs["vector_path"]
    output.parent.mkdir()
    boundary = gpd.GeoDataFrame({"adm1_pcode": ["PS02"]}, geometry=[box(0, 0, 1, 1)], crs="EPSG:4326")
    boundary.to_file(output, layer="gaza_boundary", index=False)
    reference = layer["qgis_reference"]
    reference["path"].parent.mkdir(parents=True)
    source.iloc[:2].assign(OBJECTID=[1, 2]).to_file(reference["path"], layer=reference["layer"], index=False)

    summary = prepare_unosat_buildings(tmp_path)
    assert summary["Python sites"] == summary["Matching Z"] == summary["Matching shared attributes"] == 2
    saved = gpd.read_file(output, layer=layer["output_layer"])
    assert saved.crs.to_epsg() == 9707 and saved[DAMAGE_CLASS_FIELD].isna().sum() == 1
    schema = read_info(output, layer=layer["output_layer"])
    assert dict(zip(schema["fields"], schema["dtypes"]))[DAMAGE_CLASS_FIELD] == "int16"
    assert gpd.read_file(output, layer="gaza_boundary").adm1_pcode.tolist() == ["PS02"]
