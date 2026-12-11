import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import LineString, Point

from rubbleloop.analysis.road_proximity_damage import (
    analyze_road_proximity_damage,
    summarize_road_damage,
)


@pytest.fixture
def roads():
    return gpd.GeoDataFrame(
        {
            "RoadType": ["primary", "secondary"],
            "DamageStatus": [1, 3],
            "Length_m": [100, 200],
        },
        geometry=[
            LineString([(0, 0), (100, 0)]),
            LineString([(0, 200), (100, 200)]),
        ],
        crs="EPSG:32636",
    )


@pytest.fixture
def buildings():
    return gpd.GeoDataFrame(
        {
            "Main_Damage_Site_Class_13": [1, 2, 3],
        },
        geometry=[
            Point(50, 10),   # Near first road
            Point(50, 50),   # Outside 20m distance
            Point(50, 210),  # Near second road
        ],
        crs="EPSG:32636",
    )


def test_analyze_road_proximity_damage(roads, buildings):
    result = analyze_road_proximity_damage(
        roads,
        buildings,
        distance_m=20,
    )

    assert len(result) == 2
    assert result.crs.to_string() == "EPSG:32636"

    assert result.loc[0, "road_length_m"] == pytest.approx(100)
    assert result.loc[1, "road_length_m"] == pytest.approx(100)

    assert result.loc[0, "nearby_building_count"] == 1
    assert result.loc[1, "nearby_building_count"] == 1

    assert result.loc[0, "road_type"] == "primary"
    assert result.loc[1, "road_damage_code"] == 3


def test_summarize_road_damage(roads, buildings):
    result = analyze_road_proximity_damage(
        roads,
        buildings,
        distance_m=20,
    )

    summary = summarize_road_damage(result)

    assert summary["total_road_segments"] == 2
    assert summary["total_road_length_m"] == pytest.approx(200)
    assert summary["total_nearby_buildings"] == 2

    assert len(summary["by_road_type"]) == 2
    assert len(summary["by_damage_code"]) == 2


@pytest.mark.parametrize(
    "distance",
    [0, -1, float("inf"), float("nan"), "100", True],
)
def test_invalid_distance_raises_error(roads, buildings, distance):
    with pytest.raises(ValueError):
        analyze_road_proximity_damage(
            roads,
            buildings,
            distance_m=distance,
        )


def test_missing_road_fields_raises_error(buildings):
    invalid_roads = gpd.GeoDataFrame(
        {"RoadType": ["primary"]},
        geometry=[LineString([(0, 0), (100, 0)])],
        crs="EPSG:32636",
    )

    with pytest.raises(ValueError, match="missing required fields"):
        analyze_road_proximity_damage(
            invalid_roads,
            buildings,
            distance_m=20,
        )