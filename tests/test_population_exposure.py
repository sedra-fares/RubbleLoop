
"""Unit tests for population exposure analysis."""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
from affine import Affine
from shapely.geometry import box

from rubbleloop.analysis import population_exposure as module


@pytest.fixture
def sample_zones():
    """Create a synthetic residential zone."""
    return gpd.GeoDataFrame(
        {
            "osm_id": [101],
            "fclass": ["residential"],
            "name": ["Test Residential Area"],
        },
        geometry=[box(0, 0, 2, 2)],
        crs="EPSG:4326",
    )


@pytest.fixture
def mocked_population_data(monkeypatch):
    """Mock population raster access using a small synthetic raster."""
    values = np.array(
        [
            [1.0, 2.0],
            [3.0, 4.0],
        ],
        dtype=np.float32,
    )

    valid_mask = np.array(
        [
            [True, False],
            [True, True],
        ]
    )

    transform = Affine(1, 0, 0, 0, -1, 2)

    monkeypatch.setattr(
        module,
        "get_population_info",
        lambda repository_root: {"crs": "EPSG:4326"},
    )

    monkeypatch.setattr(
        module,
        "read_population_window",
        lambda repository_root, bounds, bounds_crs: (
            values.copy(),
            valid_mask.copy(),
            transform,
        ),
    )

    return values, valid_mask


def test_analyze_population_exposure_returns_expected_population(
    monkeypatch,
    sample_zones,
    mocked_population_data,
):
    """Population should sum valid pixels inside the residential zone."""
    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name, columns: sample_zones.copy(),
    )

    result = module.analyze_population_exposure(Path("."))

    zone_result = result["population_by_residential_area"][0]

    assert result["total_residential_zones"] == 1
    assert result["total_estimated_population"] == pytest.approx(8.0)

    assert zone_result["osm_id"] == 101
    assert zone_result["name"] == "Test Residential Area"
    assert zone_result["estimated_population"] == pytest.approx(8.0)

    assert zone_result["valid_pixel_count"] == 3
    assert zone_result["zero_population_pixel_count"] == 0
    assert zone_result["nodata_pixel_count"] == 1


def test_all_touched_population_is_reported(
    monkeypatch,
    sample_zones,
    mocked_population_data,
):
    """The all-touched sensitivity estimate should be returned."""
    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name, columns: sample_zones.copy(),
    )

    result = module.analyze_population_exposure(Path("."))

    zone_result = result["population_by_residential_area"][0]

    assert result["sensitivity_method"] == "all_touched"
    assert zone_result["all_touched_estimated_population"] == pytest.approx(
        8.0
    )
    assert zone_result["all_touched_valid_pixel_count"] == 3


def test_empty_zones_raise_value_error(monkeypatch):
    """An empty residential layer should be rejected."""
    empty_zones = gpd.GeoDataFrame(
        {
            "osm_id": [],
            "fclass": [],
            "name": [],
        },
        geometry=[],
        crs="EPSG:4326",
    )

    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name, columns: empty_zones,
    )

    with pytest.raises(ValueError, match="empty"):
        module.analyze_population_exposure(Path("."))


def test_duplicate_osm_ids_raise_value_error(sample_zones):
    """Duplicate zone IDs should be rejected."""
    duplicated = gpd.GeoDataFrame(
        {
            "osm_id": [101, 101],
            "fclass": ["residential", "residential"],
            "name": ["Area A", "Area B"],
        },
        geometry=[box(0, 0, 1, 1), box(1, 1, 2, 2)],
        crs="EPSG:4326",
    )

    with pytest.raises(ValueError, match="duplicate"):
        module._validate_residential_zones(duplicated)


def test_invalid_geometry_raises_value_error():
    """Invalid polygon geometry should be rejected."""
    invalid_zones = gpd.GeoDataFrame(
        {
            "osm_id": [101],
            "fclass": ["residential"],
            "name": ["Invalid Area"],
        },
        geometry=[
            box(0, 0, 1, 1).buffer(0).boundary
        ],
        crs="EPSG:4326",
    )

    with pytest.raises(ValueError, match="Polygon"):
        module._validate_residential_zones(invalid_zones)


def test_input_zones_are_not_modified(
    monkeypatch,
    sample_zones,
    mocked_population_data,
):
    """Analysis should not modify the original zones GeoDataFrame."""
    original = sample_zones.copy(deep=True)

    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name, columns: sample_zones,
    )

    module.analyze_population_exposure(Path("."))

    assert sample_zones.equals(original)


def test_non_finite_population_values_are_counted_as_nodata(
    monkeypatch,
):
    """NaN and infinite population values should be excluded and counted."""
    values = np.array(
        [
            [1.0, np.nan],
            [np.inf, 3.0],
        ],
        dtype=np.float32,
    )

    valid_mask = np.ones((2, 2), dtype=bool)
    transform = Affine(1, 0, 0, 0, -1, 2)

    monkeypatch.setattr(
        module,
        "read_population_window",
        lambda repository_root, bounds, bounds_crs: (
            values.copy(),
            valid_mask.copy(),
            transform,
        ),
    )

    result = module._calculate_zone_stats(
        geometry=box(0, 0, 2, 2),
        repository_root=Path("."),
        raster_crs="EPSG:4326",
        all_touched=False,
    )

    assert result["estimated_population"] == pytest.approx(4.0)
    assert result["valid_pixel_count"] == 2
    assert result["zero_population_pixel_count"] == 0
    assert result["nodata_pixel_count"] == 2
