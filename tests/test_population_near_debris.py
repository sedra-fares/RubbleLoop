
"""Unit tests for population near debris analysis."""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import box

from rubbleloop.analysis import population_near_debris as module


@pytest.fixture
def sample_debris():
    """Create synthetic debris cells in the project's metric CRS."""
    return gpd.GeoDataFrame(
        {
            "debris_0725": [100.0, 200.0, np.nan],
        },
        geometry=[
            box(620000, 3480000, 620010, 3480010),
            box(620005, 3480000, 620015, 3480010),
            box(620020, 3480000, 620030, 3480010),
        ],
        crs="EPSG:32636",
    )


@pytest.fixture
def mocked_population_stats(monkeypatch):
    """Mock population statistics for the exposure geometry."""
    calls = []

    def fake_calculate_population_stats(
        geometry,
        repository_root,
        raster_crs,
        all_touched,
    ):
        calls.append(
            {
                "geometry": geometry,
                "repository_root": repository_root,
                "raster_crs": raster_crs,
                "all_touched": all_touched,
            }
        )

        if all_touched:
            return {
                "estimated_population": 150.0,
                "valid_pixel_count": 5,
                "zero_population_pixel_count": 1,
                "nodata_pixel_count": 2,
            }

        return {
            "estimated_population": 100.0,
            "valid_pixel_count": 4,
            "zero_population_pixel_count": 1,
            "nodata_pixel_count": 1,
        }

    monkeypatch.setattr(
        module,
        "_calculate_population_stats",
        fake_calculate_population_stats,
    )

    monkeypatch.setattr(
        module,
        "get_population_info",
        lambda repository_root: {"crs": "EPSG:4326"},
    )

    return calls


def test_analyze_population_near_debris_returns_expected_result(
    monkeypatch,
    sample_debris,
    mocked_population_stats,
):
    """The analysis should return expected population statistics."""
    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name: sample_debris.copy(),
    )

    result = module.analyze_population_near_debris(
        Path("."),
        distance_m=100,
    )

    assert isinstance(result, gpd.GeoDataFrame)
    assert len(result) == 1
    assert result.crs.to_epsg() == 32636

    row = result.iloc[0]

    assert row["layer"] == module.DEBRIS_LAYER
    assert row["distance_m"] == pytest.approx(100.0)
    assert row["debris_cells"] == 2
    assert row["buffered_area_km2"] > 0

    assert row["estimated_population"] == pytest.approx(100.0)
    assert row["valid_pixel_count"] == 4
    assert row["zero_population_pixel_count"] == 1
    assert row["nodata_pixel_count"] == 1

    assert row["all_touched_estimated_population"] == pytest.approx(150.0)
    assert row["all_touched_valid_pixel_count"] == 5


def test_only_known_positive_debris_cells_are_used(
    monkeypatch,
    sample_debris,
    mocked_population_stats,
):
    """Null and non-positive debris quantities should be excluded."""
    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name: sample_debris.copy(),
    )

    result = module.analyze_population_near_debris(Path("."))

    assert result.iloc[0]["debris_cells"] == 2


def test_overlapping_buffers_are_dissolved(
    monkeypatch,
    sample_debris,
    mocked_population_stats,
):
    """Overlapping buffers should be dissolved into one exposure geometry."""
    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name: sample_debris.copy(),
    )

    result = module.analyze_population_near_debris(
        Path("."),
        distance_m=100,
    )

    geometry = result.geometry.iloc[0]

    metric_debris = sample_debris.iloc[:2].to_crs(module.METRIC_CRS)
    individual_buffer_area = metric_debris.geometry.buffer(100).area.sum()

    assert geometry.geom_type in ["Polygon", "MultiPolygon"]
    assert geometry.area < individual_buffer_area


def test_analyze_population_near_debris_does_not_modify_input(
    monkeypatch,
    sample_debris,
    mocked_population_stats,
):
    """The original debris GeoDataFrame should remain unchanged."""
    original = sample_debris.copy(deep=True)

    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name: sample_debris,
    )

    module.analyze_population_near_debris(Path("."))

    assert sample_debris.equals(original)


@pytest.mark.parametrize(
    "distance",
    [0, -1, float("inf"), float("-inf"), float("nan"), True, "100"],
)
def test_invalid_distance_raises_value_error(distance):
    """Invalid buffer distances should be rejected."""
    with pytest.raises(ValueError, match="Distance"):
        module.analyze_population_near_debris(
            Path("."),
            distance_m=distance,
        )


def test_empty_debris_layer_raises_value_error(monkeypatch):
    """An empty debris layer should be rejected."""
    empty_debris = gpd.GeoDataFrame(
        {"debris_0725": []},
        geometry=[],
        crs="EPSG:32636",
    )

    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name: empty_debris,
    )

    with pytest.raises(ValueError, match="empty"):
        module.analyze_population_near_debris(Path("."))


def test_no_positive_debris_cells_raise_value_error(monkeypatch):
    """A debris layer without known positive quantities should be rejected."""
    debris = gpd.GeoDataFrame(
        {"debris_0725": [np.nan, 0.0, -1.0]},
        geometry=[
            box(620000, 3480000, 620010, 3480010),
            box(620020, 3480000, 620030, 3480010),
            box(620040, 3480000, 620050, 3480010),
        ],
        crs="EPSG:32636",
    )

    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name: debris,
    )

    with pytest.raises(ValueError, match="positive debris"):
        module.analyze_population_near_debris(Path("."))


def test_missing_debris_field_raises_value_error(monkeypatch):
    """The required debris quantity field should be present."""
    debris = gpd.GeoDataFrame(
        {"other_field": [100.0]},
        geometry=[box(620000, 3480000, 620010, 3480010)],
        crs="EPSG:32636",
    )

    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name: debris,
    )

    with pytest.raises(ValueError, match="missing required columns"):
        module.analyze_population_near_debris(Path("."))


def test_missing_crs_raises_value_error(monkeypatch):
    """A debris layer without CRS should be rejected."""
    debris = gpd.GeoDataFrame(
        {"debris_0725": [100.0]},
        geometry=[box(620000, 3480000, 620010, 3480010)],
    )

    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name: debris,
    )

    with pytest.raises(ValueError, match="CRS"):
        module.analyze_population_near_debris(Path("."))


def test_population_stats_are_calculated_using_both_methods(
    monkeypatch,
    sample_debris,
    mocked_population_stats,
):
    """Pixel-center and all-touched methods should both be called."""
    monkeypatch.setattr(
        module,
        "load_vector_layer",
        lambda repository_root, layer_name: sample_debris.copy(),
    )

    module.analyze_population_near_debris(Path("."))

    assert len(mocked_population_stats) == 2
    assert mocked_population_stats[0]["all_touched"] is False
    assert mocked_population_stats[1]["all_touched"] is True
    assert mocked_population_stats[0]["raster_crs"] == "EPSG:4326"
    assert mocked_population_stats[1]["raster_crs"] == "EPSG:4326"
