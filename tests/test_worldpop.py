"""Synthetic checks for native-grid WorldPop masking and reference comparison."""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.worldpop import compare_pixels, population_masks, population_stats, prepare_worldpop

NODATA = -99999
TRANSFORM = from_origin(0, 4, 1, 1)


def write_raster(path, values, transform=TRANSFORM):
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path, "w", driver="GTiff", width=values.shape[1], height=values.shape[0],
        count=1, crs="EPSG:4326", dtype="float32", nodata=NODATA, transform=transform,
    ) as raster:
        raster.write(values.astype("float32"), 1)


def test_native_window_preserves_zero_and_nodata(tmp_path):
    path = tmp_path / "source.tif"
    values = np.arange(16).reshape(4, 4)
    values[1, 1], values[1, 2] = 0, NODATA
    write_raster(path, values)
    with rasterio.open(path) as source:
        window, center, touched = population_masks(source, box(1.2, 1.6, 3.2, 2.8), 1)
        assert window.flatten() == (1, 1, 3, 2)
        assert source.window_transform(window) == from_origin(1, 3, 1, 1)
    np.testing.assert_array_equal(center, [[0, NODATA, NODATA], [NODATA, NODATA, NODATA]])
    assert center.dtype == touched.dtype == np.float32
    assert population_stats(center, NODATA)["zero_pixels"] == 1
    assert population_stats(touched, NODATA)["valid_pixels"] == 5


def test_compare_distinguishes_mask_and_value_changes(tmp_path):
    left, right = tmp_path / "left.tif", tmp_path / "right.tif"
    write_raster(left, np.array([[0, 2], [3, NODATA]]))
    write_raster(right, np.array([[0, 4], [NODATA, NODATA]]))
    with rasterio.open(left) as output, rasterio.open(right) as reference:
        assert compare_pixels(output, reference) == {
            "mask_mismatches": 1, "common_valid_pixels": 2, "value_mismatches": 1,
            "maximum_absolute_difference": 2.0,
        }
    write_raster(right, np.array([[0, 4], [NODATA, NODATA]]), from_origin(0.25, 4, 1, 1))
    with rasterio.open(left) as output, rasterio.open(right) as reference:
        with pytest.raises(ValueError, match="same grid"):
            compare_pixels(output, reference)


def test_configured_round_trip_crops_at_source_edge(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    originals = Path(__file__).resolve().parents[1] / "config"
    for name in ("datasets.yaml", "preprocessing.yaml"):
        (config_dir / name).write_bytes((originals / name).read_bytes())
    config = load_configuration(tmp_path)
    dataset = config.datasets["worldpop"]
    layer = dataset["layers"]["population"]
    write_raster(dataset["raw_path"], np.array([[8, 9], [0, 2]]))
    boundary = gpd.GeoDataFrame({"adm1_pcode": ["PS02"]}, geometry=[box(0, 1.9, 2, 3)], crs="EPSG:4326")
    gpkg = config.python_outputs["vector_path"]
    gpkg.parent.mkdir(parents=True)
    boundary.to_file(gpkg, layer="gaza_boundary", index=False)
    write_raster(layer["qgis_reference"]["path"], np.array([[0, 2]]), from_origin(0, 3, 1, 1))

    report = prepare_worldpop(tmp_path)
    assert report["QGIS pixel comparison"]["value_mismatches"] == 0
    assert report["Outside source raster (m²)"] > 0
    assert report["Source window (column, row, width, height)"] == (0, 1, 2, 1)
    with rasterio.open(config.python_outputs["raster_path"]) as saved:
        assert saved.transform == from_origin(0, 3, 1, 1)
        assert saved.dtypes == ("float32",) and saved.nodata == NODATA
        assert saved.compression == rasterio.enums.Compression.lzw
        np.testing.assert_array_equal(saved.read(1), [[0, 2]])
