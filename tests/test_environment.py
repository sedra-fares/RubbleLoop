"""Smoke tests for the local Python environment using synthetic data."""

from importlib import import_module

import geopandas as gpd
import numpy as np
import pyogrio
import pytest
import rasterio
from pyproj import Transformer
from rasterio.transform import from_origin
from shapely.geometry import Point


def test_rubbleloop_import():
    package = import_module("rubbleloop")
    assert package.__name__ == "rubbleloop"


@pytest.mark.parametrize(
    "module",
    [
        "geopandas",
        "shapely",
        "pyogrio",
        "pyproj",
        "rasterio",
        "pandas",
        "numpy",
        "mcp",
        "fastapi",
        "streamlit",
        "folium",
        "pytest",
    ],
)
def test_required_dependency_imports(module):
    assert import_module(module).__name__ == module


def test_vector_geometry():
    point = Point(0, 0)
    vectors = gpd.GeoDataFrame({"name": ["sample"]}, geometry=[point], crs="EPSG:3857")
    assert vectors.crs.to_epsg() == 3857
    buffered = vectors.geometry.iloc[0].buffer(2)
    assert buffered.contains(Point(1, 0))
    assert not buffered.intersects(Point(3, 0))


def test_coordinate_transformation():
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    assert transformer.transform(1, 0) == pytest.approx((111319.490793, 0))


def test_geopackage_round_trip(tmp_path):
    path = tmp_path / "sample.gpkg"
    original = gpd.GeoDataFrame(
        {"name": ["sample"]}, geometry=[Point(1, 2)], crs="EPSG:4326"
    )

    pyogrio.write_dataframe(original, path, layer="points", driver="GPKG")
    restored = pyogrio.read_dataframe(path, layer="points")

    assert pyogrio.read_info(path, layer="points")["driver"] == "GPKG"
    assert restored["name"].tolist() == ["sample"]
    assert restored.crs == original.crs
    assert restored.geometry.iloc[0].equals(original.geometry.iloc[0])


def test_geotiff_round_trip(tmp_path):
    path = tmp_path / "sample.tif"
    values = np.array([[1, 2], [3, -9999]], dtype=np.float32)
    transform = from_origin(0, 2, 1, 1)

    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype=values.dtype,
        crs="EPSG:4326",
        transform=transform,
        nodata=-9999,
    ) as raster:
        raster.write(values, 1)

    with rasterio.open(path) as raster:
        assert raster.driver == "GTiff"
        assert raster.dtypes == ("float32",)
        np.testing.assert_array_equal(raster.read(1), values)
        assert raster.crs.to_epsg() == 4326
        assert raster.transform == transform
        assert raster.nodata == -9999
