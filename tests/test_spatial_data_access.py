"""Exercise the read-only interface using synthetic GeoPackage and GeoTIFF files."""

from pathlib import Path
from shutil import copytree
import re
from sys import exc_info
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds
from shapely.geometry import LineString, Point, box

from rubbleloop.core.config import load_configuration
from rubbleloop.data_access.spatial import (
    get_population_info,
    get_vector_info,
    list_available_layers,
    load_vector_layer,
    read_population_window,
)

ROADS = "unosat_roads_gaza"
FACILITIES = "critical_facility_points_gaza"
DEBRIS = "unep_debris_gaza"
NODATA = -99999
TRANSFORM = from_origin(0, 4, 1, 1)


@pytest.fixture
def repository(tmp_path):
    copytree(Path(__file__).resolve().parents[1] / "config", tmp_path / "config")
    registry = tmp_path / "config/datasets.yaml"
    registry.write_text(registry.read_text().replace("data/processed/", "local/approved/"))
    (tmp_path / "local/approved").mkdir(parents=True)
    return tmp_path, load_configuration(tmp_path).python_outputs


@pytest.fixture
def vectors(repository):
    root, output = repository
    path = output["vector_path"]
    roads = gpd.GeoDataFrame(
        {"OBJECTID": [33, 44], "Classification3": np.array([2, 5], dtype=np.int16)},
        geometry=[
            LineString([(500000, 3400000, 8), (500010, 3400000, 9)]),
            LineString([(500200, 3400200, 3), (500210, 3400200, 4)]),
        ],
        crs="EPSG:3857",
    )
    roads.to_file(path, layer=ROADS, index=False)
    facilities = gpd.GeoDataFrame(
        {"osm_id": ["43"], "source_layer": ["gis_osm_pois_free"], "source_fid": [9],
         "name": ["Example clinic"]},
        geometry=[Point(34, 31)], crs="OGC:CRS84",
    )
    facilities.to_file(path, layer=FACILITIES, index=False)
    debris = gpd.GeoDataFrame(
        {"debris_0725": [0.0]}, geometry=[box(500000, 3400000, 500010, 3400010)],
        index=pd.Index([71], name="fid"), crs="EPSG:32636",
    )
    debris.to_file(path, layer=DEBRIS, index=True)
    facilities.to_file(path, layer="unapproved_extra", index=False)
    return root


@pytest.fixture
def population(repository):
    root, output = repository
    data = np.arange(1, 17, dtype=np.float32).reshape((4, 4))
    data[1, 1], data[1, 2] = 0, NODATA
    with rasterio.open(
        output["raster_path"], "w", driver="GTiff", width=4, height=4, count=1,
        crs="EPSG:4326", dtype="float32", nodata=NODATA, transform=TRANSFORM,
    ) as raster:
        raster.write(data, 1)
    return root


def test_availability_and_unknown_layers(vectors):
    available = list_available_layers(vectors)
    assert len(available) == 9
    assert {name for name, present in available.items() if present} == {ROADS, FACILITIES, DEBRIS}
    assert "unapproved_extra" not in available
    for name in ("unapproved_extra", "gis_osm_roads_free", []):
        with pytest.raises(ValueError, match="Unknown approved vector layer"):
            load_vector_layer(vectors, name)
    with pytest.raises(ValueError, match="Unknown approved vector layer"):
        get_vector_info(vectors, "unapproved_extra")
    with pytest.raises(ValueError, match="Could not open approved vector layer 'gaza_boundary'"):
        load_vector_layer(vectors, "gaza_boundary")


def test_missing_outputs_are_reported(repository):
    root, output = repository

    # A dataset at the conventional path does not substitute
    # for the configured file.
    (root / "data/processed").mkdir(parents=True)
    (root / "data/processed/rubble_loop.gpkg").touch()

    available = list_available_layers(root)
    assert len(available) == 9 and not any(available.values())

    # Check missing vector output.
    for read in (load_vector_layer, get_vector_info):
        with pytest.raises(FileNotFoundError) as exc_info:
            read(root, ROADS)

        expected_path = output["vector_path"]
        actual_message = str(exc_info.value)

        assert str(expected_path) in actual_message

    # Check missing population raster.
    with pytest.raises(
        FileNotFoundError,
        match="processed WorldPop GeoTIFF"
    ):
        get_population_info(root)

    with pytest.raises(
        FileNotFoundError,
        match=output["raster_path"].name
    ):
        read_population_window(root, (0, 0, 1, 1))

def test_vector_bbox_attribute_selection_preserves_ids_crs_and_z(vectors):
    result = load_vector_layer(vectors, ROADS, bbox=(499999, 3399999, 500011, 3400001),
                               columns=["Classification3"])
    assert list(result.index) == [1] and result.index.name == "fid"
    assert set(result.columns) == {"OBJECTID", "Classification3", "geometry"}
    assert result.crs.to_epsg() == 3857
    assert result.OBJECTID.tolist() == [33] and result.Classification3.tolist() == [2]
    assert list(result.geometry.iloc[0].coords) == [(500000, 3400000, 8), (500010, 3400000, 9)]
    assert load_vector_layer(vectors, ROADS, bbox=(0, 0, 1, 1)).empty
    assert load_vector_layer(vectors, ROADS).OBJECTID.tolist() == [33, 44]


def test_empty_columns_keeps_facility_ids_and_debris_fid(vectors):
    points = load_vector_layer(vectors, FACILITIES, columns=[])
    assert set(points.columns) == {"osm_id", "source_layer", "source_fid", "geometry"}
    assert points.iloc[0].osm_id == "43" and points.iloc[0].source_fid == 9
    debris = load_vector_layer(vectors, DEBRIS, columns=["fid"])
    assert list(debris.columns) == ["geometry"]
    assert debris.index.tolist() == [71]


def test_vector_metadata_uses_stored_types_and_bounds(vectors):
    info = get_vector_info(vectors, ROADS)
    assert info["crs"] == "EPSG:3857" and info["geometry_type"] == "LineString Z"
    assert info["feature_count"] == 2 and set(info["fields"]) == {"OBJECTID", "Classification3"}
    assert info["fid_column"] == "fid" and info["source_identifier_fields"] == ("OBJECTID",)
    assert info["field_types"] == {"OBJECTID": "OFTInteger64", "Classification3": "OFTInteger"}
    assert info["field_subtypes"]["Classification3"] == "OFSTInt16"
    assert info["extent"] == (500000, 3400000, 500210, 3400200)


@pytest.mark.parametrize("columns, message", [
    ("OBJECTID", "sequence"), ([1], "sequence"), (["OBJECTID", "OBJECTID"], "duplicates"),
    (["made_up"], "Unknown attribute columns: made_up"),
])
def test_invalid_vector_columns(vectors, columns, message):
    with pytest.raises(ValueError, match=message):
        load_vector_layer(vectors, ROADS, columns=columns)


@pytest.mark.parametrize("bounds", [(0, 1, 2), (0, 1, 0, 2), (1, 2, 0, 3), (0, 0, float("nan"), 1),
                                    (True, 0, 2, 3), {0, 1, 2, 3}])
def test_invalid_bounds(repository, bounds):
    root, output = repository
    output["vector_path"].touch()
    with pytest.raises(ValueError, match="bbox"):
        load_vector_layer(root, ROADS, bbox=bounds)
    with pytest.raises(ValueError, match="bounds"):
        read_population_window(root, bounds)


def test_population_info_and_exact_window(population):
    info = get_population_info(population)
    assert info["crs"].to_epsg() == 4326 and (info["width"], info["height"]) == (4, 4)
    assert info["transform"] == TRANSFORM and info["bounds"] == (0, 0, 4, 4)
    assert info["nodata"] == NODATA and info["dtype"] == "float32"

    data, valid, transform = read_population_window(population, (1, 2, 3, 3))
    np.testing.assert_array_equal(data, [[0, NODATA]])
    np.testing.assert_array_equal(valid, [[True, False]])
    assert data.dtype == np.float32 and valid.dtype == np.bool_
    assert transform == from_origin(1, 3, 1, 1)


def test_population_reprojects_bounds_only_and_clips_to_extent(population):
    bounds = (-0.1, 1.2, 1.4, 2.9)
    requested = transform_bounds("EPSG:4326", "EPSG:3857", *bounds)
    data, valid, transform = read_population_window(population, requested, bounds_crs="EPSG:3857")
    np.testing.assert_array_equal(data, [[5, 0], [9, 10]])
    assert valid.all() and transform == from_origin(0, 3, 1, 1)


def test_population_rejects_no_overlap_and_invalid_crs(population):
    with pytest.raises(ValueError, match="do not overlap"):
        read_population_window(population, (4, 1, 5, 2))
    with pytest.raises(ValueError, match="Invalid bounds_crs"):
        read_population_window(population, (1, 1, 2, 2), bounds_crs="NOT-CRS")
