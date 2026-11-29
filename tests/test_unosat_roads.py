"""Synthetic checks for UNOSAT road clipping, XYZ, and nullable classes."""

from pathlib import Path

import geopandas as gpd
import pytest
from pyogrio import read_info
from pyproj import CRS
from shapely.geometry import MultiLineString, box

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.osm_roads import clip_roads
from rubbleloop.preprocessing.unosat_roads import compare_roads, prepare_unosat_roads, validate_roads

CRS3857 = CRS.from_epsg(3857)


def sample_roads():
    return gpd.GeoDataFrame(
        {"OBJECTID": [1, 2, 3], "Classification3": [1, None, None],
         "RoadType": ["road", "street", "road"], "SensorDate3": [None] * 3,
         "DamageStatus3": [None] * 3, "Governorate": [None] * 3,
         "Length_m": [4.0, 1.0, 1.0], "Length_km": [0.004, 0.001, 0.001]},
        geometry=[
            MultiLineString([[(-1, 1, 0), (3, 1, 4)]]),
            MultiLineString([[(0, 0.5, 10), (1, 0.5, 11)]]),
            MultiLineString([[(3, 3, 20), (4, 3, 21)]]),
        ],
        crs=CRS3857,
    ).astype({"Classification3": "Int16"})


def test_clipping_preserves_attributes_and_interpolates_new_z():
    mask = box(0, 0, 2, 2)
    boundary = gpd.GeoDataFrame(geometry=[mask], crs=CRS3857)
    result = clip_roads(sample_roads(), boundary)
    validate_roads(result, mask, CRS3857)
    assert result["OBJECTID"].tolist() == [1, 2]
    assert result["Classification3"].isna().tolist() == [False, True]
    assert result["Length_m"].tolist() == [4, 1]
    assert list(result.geometry.iloc[0].geoms[0].coords) == [(0, 1, 1), (2, 1, 3)]
    assert list(result.geometry.iloc[1].geoms[0].coords) == [(0, 0.5, 10), (1, 0.5, 11)]


def test_validation_rejects_2d_and_outside_geometry():
    roads = sample_roads()
    with pytest.raises(ValueError, match="finite XYZ"):
        validate_roads(roads.set_geometry(roads.geometry.force_2d()), box(-2, -2, 5, 5), CRS3857)
    with pytest.raises(ValueError, match="extend outside"):
        validate_roads(roads, box(0, 0, 2, 2), CRS3857)


def test_compare_checks_z_independently_of_xy_and_null_attributes():
    roads = sample_roads().iloc[1:2].copy()
    reference = roads.set_geometry([MultiLineString([[(1, 0.5, 11), (0, 0.5, 12)]])])
    comparison = compare_roads(roads, reference)
    assert comparison["Matching XY topology"] == comparison["Matching shared attributes"] == 1
    assert comparison["Matching normalized XYZ"] == 0


def test_geopackage_round_trip_keeps_null_integer_class_and_sibling_layer(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    original = Path(__file__).resolve().parents[1] / "config"
    registry = (original / "datasets.yaml").read_text()
    registry = registry.replace(
        "data/raw/unosat_roads/CE20231007PSE_UNOSAT_OCHA_GazaStrip_RoadCDA_20250708_GDB_v1.gdb",
        "data/raw/roads.gpkg",
    )
    (config_dir / "datasets.yaml").write_text(registry)
    (config_dir / "preprocessing.yaml").write_bytes((original / "preprocessing.yaml").read_bytes())
    config = load_configuration(tmp_path)
    dataset = config.datasets["unosat_roads"]
    layer = dataset["layers"]["road_damage"]
    source = sample_roads()
    dataset["raw_path"].parent.mkdir(parents=True)
    source.drop(columns="OBJECTID").to_file(dataset["raw_path"], layer=layer["source_layer"], index=False)
    output = config.python_outputs["vector_path"]
    output.parent.mkdir()
    boundary = gpd.GeoDataFrame({"adm1_pcode": ["PS02"]}, geometry=[box(0, 0, 2, 2)], crs=CRS3857)
    boundary.to_file(output, layer="gaza_boundary", index=False)
    ref = layer["qgis_reference"]
    ref["path"].parent.mkdir(parents=True)
    clip_roads(source, boundary).to_file(ref["path"], layer=ref["layer"], index=False)

    result = prepare_unosat_roads(tmp_path)
    assert result["Python roads"] == result["Matching normalized XYZ"] == 2
    assert result["Missing Python classifications"] == 1
    schema = read_info(output, layer=layer["output_layer"])
    assert dict(zip(schema["fields"], schema["dtypes"]))["Classification3"] == "int16"
    assert gpd.read_file(output, layer="gaza_boundary")["adm1_pcode"].tolist() == ["PS02"]
