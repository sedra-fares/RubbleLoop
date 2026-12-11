import geopandas as gpd
import pytest
from shapely.geometry import Point, LineString

from rubbleloop.analysis.buffer_proximity import (
    create_buffer,
    find_features_within_distance,
    calculate_proximity_statistics,
)


@pytest.fixture
def source_gdf():
    return gpd.GeoDataFrame(
        {"source_id": [1, 2]},
        geometry=[
            Point(0, 0),
            Point(100, 100),
        ],
        crs="EPSG:32636",
    )


@pytest.fixture
def target_gdf():
    return gpd.GeoDataFrame(
        {"target_id": [1, 2, 3]},
        geometry=[
            Point(5, 0),
            Point(20, 0),
            Point(105, 100),
        ],
        crs="EPSG:32636",
    )


def test_create_buffer_returns_expected_geometry(source_gdf):
    result = create_buffer(source_gdf, 10)

    assert isinstance(result, gpd.GeoDataFrame)
    assert len(result) == len(source_gdf)
    assert result.crs.to_epsg() == 32636
    assert result.geometry.iloc[0].area > 0


def test_create_buffer_does_not_modify_input(source_gdf):
    original = source_gdf.copy()

    create_buffer(source_gdf, 10)

    assert source_gdf.equals(original)


@pytest.mark.parametrize("distance", [0, -1, float("inf"), float("nan"), True])
def test_create_buffer_rejects_invalid_distance(source_gdf, distance):
    with pytest.raises(ValueError):
        create_buffer(source_gdf, distance)


def test_find_features_within_distance(source_gdf, target_gdf):
    result = find_features_within_distance(
        source_gdf,
        target_gdf,
        distance_m=10,
    )

    assert isinstance(result, gpd.GeoDataFrame)
    assert set(result["target_id"]) == {1, 3}


def test_calculate_proximity_statistics(source_gdf, target_gdf):
    result = calculate_proximity_statistics(
        source_gdf,
        target_gdf,
        distance_m=10,
    )

    assert "nearby_count" in result.columns
    assert result["nearby_count"].tolist() == [1, 1]


def test_calculate_proximity_statistics_with_no_matches(source_gdf, target_gdf):
    result = calculate_proximity_statistics(
        source_gdf,
        target_gdf,
        distance_m=1,
    )

    assert result["nearby_count"].tolist() == [0, 0]


def test_proximity_results_use_metric_crs(source_gdf, target_gdf):
    result = find_features_within_distance(
        source_gdf,
        target_gdf,
        distance_m=10,
    )

    assert result.crs.to_epsg() == 32636