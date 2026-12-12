
"""Tests for debris quantity aggregation by locality and neighborhood."""

import geopandas as gpd
import pytest
from shapely.geometry import box

from rubbleloop.analysis.debris_quantity_by_locality_neighborhood import (
    DEBRIS_FIELD,
    _aggregate_debris,
)


@pytest.fixture
def debris_layer():
    """Create two debris cells with known quantities."""
    return gpd.GeoDataFrame(
        {
            DEBRIS_FIELD: [100.0, 200.0],
        },
        geometry=[
            box(0, 0, 100, 100),
            box(100, 0, 200, 100),
        ],
        crs="EPSG:32636",
    )


@pytest.fixture
def areas_layer():
    """Create two adjacent areas."""
    return gpd.GeoDataFrame(
        {
            "locality_code": ["L1", "L2"],
            "NAMEEN": ["Locality 1", "Locality 2"],
        },
        geometry=[
            box(0, 0, 100, 100),
            box(100, 0, 200, 100),
        ],
        crs="EPSG:32636",
    )


def test_debris_quantity_is_allocated_by_intersection_area(
    debris_layer,
    areas_layer,
):
    """Each full cell should allocate its quantity to its own area."""
    result = _aggregate_debris(
        debris_layer,
        areas_layer,
        "locality_code",
        "NAMEEN",
    )

    assert len(result) == 2
    assert result[0]["debris_tonnes"] == pytest.approx(100.0)
    assert result[1]["debris_tonnes"] == pytest.approx(200.0)


def test_total_allocated_quantity_is_preserved(
    debris_layer,
    areas_layer,
):
    """Allocated quantities should sum to the original known total."""
    result = _aggregate_debris(
        debris_layer,
        areas_layer,
        "locality_code",
        "NAMEEN",
    )

    total_allocated = sum(
        area["debris_tonnes"] for area in result
    )

    assert total_allocated == pytest.approx(300.0)


def test_area_without_debris_returns_zero(
    debris_layer,
    areas_layer,
):
    """Areas with no intersection should remain in the output."""
    extra_area = gpd.GeoDataFrame(
        {
            "locality_code": ["L3"],
            "NAMEEN": ["Locality 3"],
        },
        geometry=[box(300, 0, 400, 100)],
        crs="EPSG:32636",
    )

    areas = gpd.GeoDataFrame(
        __import__("pandas").concat(
            [areas_layer, extra_area],
            ignore_index=True,
        ),
        crs="EPSG:32636",
    )

    result = _aggregate_debris(
        debris_layer,
        areas,
        "locality_code",
        "NAMEEN",
    )

    locality_3 = next(
        area for area in result
        if area["locality_code"] == "L3"
    )

    assert locality_3["debris_tonnes"] == 0.0
    assert locality_3["intersecting_debris_cells"] == 0


def test_partial_intersection_allocates_proportional_quantity():
    """A half-cell intersection should allocate half its quantity."""
    debris = gpd.GeoDataFrame(
        {
            DEBRIS_FIELD: [100.0],
        },
        geometry=[box(0, 0, 100, 100)],
        crs="EPSG:32636",
    )

    areas = gpd.GeoDataFrame(
        {
            "locality_code": ["L1"],
            "NAMEEN": ["Locality 1"],
        },
        geometry=[box(0, 0, 50, 100)],
        crs="EPSG:32636",
    )

    result = _aggregate_debris(
        debris,
        areas,
        "locality_code",
        "NAMEEN",
    )

    assert result[0]["debris_tonnes"] == pytest.approx(50.0)
    assert result[0]["debris_intersection_area_m2"] == pytest.approx(
        5000.0
    )


def test_intersecting_debris_cells_are_counted_uniquely(
    debris_layer,
    areas_layer,
):
    """Each debris cell should count once per area."""
    result = _aggregate_debris(
        debris_layer,
        areas_layer,
        "locality_code",
        "NAMEEN",
    )

    assert result[0]["intersecting_debris_cells"] == 1
    assert result[1]["intersecting_debris_cells"] == 1
