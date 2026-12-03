"""Check UNEP clipping, null and zero estimates, and reference handling."""

from pathlib import Path
import os
import geopandas as gpd
import pytest
from pyproj import CRS
from shapely.geometry import MultiPolygon, box

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.polygons import clip_polygons
from rubbleloop.preprocessing.unep_debris import (
    compare_cells,
    estimate_stats,
    prepare_unep_debris,
    validate_cells,
)

CRS32636 = CRS.from_epsg(32636)


def sample_cells():
    cells = gpd.GeoDataFrame(
        {"debris_0725": [8.0, None, 0.0, 100.0, 200.0]},
        geometry=[
            box(-1, 0, 1, 1), box(1, 0, 2, 1), box(0, 1, 1, 2),
            box(2, 1, 3, 2), box(4, 4, 5, 5),
        ],
        crs=CRS32636,
    )
    cells.index = [2, 4, 6, 8, 10]
    cells.index.name = "fid"
    return cells


def test_clipping_preserves_full_partial_estimate_distinguishes_null_and_zero():
    mask = box(0, 0, 2, 2)
    boundary = gpd.GeoDataFrame(geometry=[mask], crs=CRS32636)
    cells = clip_polygons(sample_cells(), boundary)
    assert cells.index.tolist() == [2, 4, 6]
    assert cells.geometry.iloc[0].area == 1
    assert cells.debris_0725.iloc[0] == 8
    assert estimate_stats(cells) == {
        "cells": 3, "known": 2, "missing": 1, "zero": 1,
        "minimum_tonnes": 0, "maximum_tonnes": 8, "total_known_tonnes": 8,
    }
    assert compare_cells(cells, cells.assign(debris_0725=[8, 0, 0]))["matching_shared_attributes"] == 2


def test_validation_rejects_invalid_crs_or_outside_geometry():
    cells = sample_cells().iloc[:1].set_geometry([MultiPolygon([box(-1, 0, 1, 1)])])
    with pytest.raises(ValueError, match="Expected debris CRS"):
        validate_cells(cells, box(0, 0, 2, 2), CRS.from_epsg(4326))
    with pytest.raises(ValueError, match="extend outside"):
        validate_cells(cells, box(0, 0, 2, 2), CRS32636)


@pytest.mark.skipif(
    os.name == "nt",
    reason="Historical UNEP reference filename contains a newline unsupported on Windows",
)
def test_round_trip_keeps_ids_sibling_layer_and_newline_reference(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    original = Path(__file__).resolve().parents[1] / "config"
    for name in ("datasets.yaml", "preprocessing.yaml"):
        (config_dir / name).write_bytes((original / name).read_bytes())
    config = load_configuration(tmp_path)
    dataset = config.datasets["unep"]
    layer = dataset["layers"]["debris"]
    dataset["raw_path"].parent.mkdir(parents=True)
    source = sample_cells()
    source.to_file(dataset["raw_path"], layer=layer["source_layer"], index=True)
    boundary = gpd.GeoDataFrame({"adm1_pcode": ["PS02"]}, geometry=[box(0, 0, 2, 2)], crs=CRS32636)
    output = config.python_outputs["vector_path"]
    output.parent.mkdir(parents=True)
    boundary.to_file(output, layer="gaza_boundary", index=False)
    ref = layer["qgis_reference"]
    ref["path"].parent.mkdir(parents=True)
    safe_path = ref["path"].with_name("original.gpkg")
    clip_polygons(source, boundary).to_file(safe_path, layer=ref["layer"], index=True)
    safe_path.rename(ref["path"])
    before = ref["path"].read_bytes()

    result = prepare_unep_debris(tmp_path)
    assert result["matching_geometries"] == result["matching_shared_attributes"] == 3
    assert result["Partially clipped cells"] == 1 and result["Excluded cells"] == 2
    assert result["Area without cell coverage (%)"] == 25
    assert ref["path"].read_bytes() == before
    assert gpd.read_file(output, layer="gaza_boundary").adm1_pcode.tolist() == ["PS02"]
