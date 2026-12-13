import geopandas as gpd
import pytest
from shapely.geometry import Point, box

from rubbleloop.analysis.debris_clusters_facilities import (
    analyze_debris_clusters_facilities,
)


@pytest.fixture
def debris_data():
    return gpd.GeoDataFrame(
        {"debris_0725": [10, 20, 30, 40, 50]},
        geometry=[
            box(0, 0, 10, 10),
            box(10, 0, 20, 10),
            box(20, 0, 30, 10),
            box(1000, 0, 1010, 10),
            box(1010, 0, 1020, 10),
        ],
        crs="EPSG:32636",
    )


@pytest.fixture
def facilities_data():
    return gpd.GeoDataFrame(
        {
            "name": ["Hospital A", "School B", "Pharmacy C"],
            "facility_type": ["hospital", "school", "pharmacy"],
            "facility_category": [
                "healthcare",
                "education",
                "healthcare",
            ],
        },
        geometry=[
            Point(15, 5),
            Point(1015, 5),
            Point(5000, 5000),
        ],
        crs="EPSG:32636",
    )


@pytest.fixture
def mock_analysis(monkeypatch, debris_data):
    assignments = [
        {"source_id": 0, "cluster_id": 0},
        {"source_id": 1, "cluster_id": 0},
        {"source_id": 2, "cluster_id": 0},
        {"source_id": 3, "cluster_id": 1},
        {"source_id": 4, "cluster_id": 1},
    ]

    monkeypatch.setattr(
        "rubbleloop.analysis.debris_clusters_facilities.load_vector_layer",
        lambda repository_root, layer_name: (
            debris_data
            if layer_name == "unep_debris_gaza"
            else facilities_data
        ),
    )

    monkeypatch.setattr(
        "rubbleloop.analysis.debris_clusters_facilities.analyze_debris_clustering",
        lambda repository_root, eps, min_samples: {
            "assignments": assignments,
            "cluster_count": 2,
            "noise_cells": 0,
        },
    )


def test_identifies_clusters_and_nearby_facilities(
    monkeypatch,
    debris_data,
    facilities_data,
):
    monkeypatch.setattr(
        "rubbleloop.analysis.debris_clusters_facilities.load_vector_layer",
        lambda repository_root, layer_name: (
            debris_data
            if layer_name == "unep_debris_gaza"
            else facilities_data
        ),
    )

    monkeypatch.setattr(
        "rubbleloop.analysis.debris_clusters_facilities.analyze_debris_clustering",
        lambda repository_root, eps, min_samples: {
            "assignments": [
                {"source_id": 0, "cluster_id": 0},
                {"source_id": 1, "cluster_id": 0},
                {"source_id": 2, "cluster_id": 0},
                {"source_id": 3, "cluster_id": 1},
                {"source_id": 4, "cluster_id": 1},
            ],
        },
    )

    result = analyze_debris_clusters_facilities(
        ".", distance_m=100
    )

    assert result["summary"]["total_clusters"] == 2
    assert result["summary"]["total_facilities"] == 3
    assert result["summary"]["clusters_with_nearby_facilities"] == 2


def test_cluster_contains_nearby_facility_information(
    monkeypatch,
    debris_data,
    facilities_data,
):
    monkeypatch.setattr(
        "rubbleloop.analysis.debris_clusters_facilities.load_vector_layer",
        lambda repository_root, layer_name: (
            debris_data
            if layer_name == "unep_debris_gaza"
            else facilities_data
        ),
    )

    monkeypatch.setattr(
        "rubbleloop.analysis.debris_clusters_facilities.analyze_debris_clustering",
        lambda repository_root, eps, min_samples: {
            "assignments": [
                {"source_id": 0, "cluster_id": 0},
                {"source_id": 1, "cluster_id": 0},
                {"source_id": 2, "cluster_id": 0},
                {"source_id": 3, "cluster_id": 1},
                {"source_id": 4, "cluster_id": 1},
            ],
        },
    )

    result = analyze_debris_clusters_facilities(
        ".", distance_m=100
    )

    clusters = result["cluster_facility_proximity"]

    first_cluster = next(
        item for item in clusters
        if item["cluster_id"] == 0
    )

    assert first_cluster["debris_cell_count"] == 3
    assert first_cluster["nearby_facilities_count"] == 1
    assert first_cluster["has_nearby_facilities"] is True
    assert first_cluster["nearest_facility"]["name"] == "Hospital A"


def test_excludes_dbscan_noise(
    monkeypatch,
    debris_data,
    facilities_data,
):
    monkeypatch.setattr(
        "rubbleloop.analysis.debris_clusters_facilities.load_vector_layer",
        lambda repository_root, layer_name: (
            debris_data
            if layer_name == "unep_debris_gaza"
            else facilities_data
        ),
    )

    monkeypatch.setattr(
        "rubbleloop.analysis.debris_clusters_facilities.analyze_debris_clustering",
        lambda repository_root, eps, min_samples: {
            "assignments": [
                {"source_id": 0, "cluster_id": 0},
                {"source_id": 1, "cluster_id": 0},
                {"source_id": 2, "cluster_id": -1},
                {"source_id": 3, "cluster_id": 1},
                {"source_id": 4, "cluster_id": 1},
            ],
        },
    )

    result = analyze_debris_clusters_facilities(
        ".", distance_m=100
    )

    clusters = result["cluster_facility_proximity"]

    assert all(
        item["cluster_id"] != -1
        for item in clusters
    )


@pytest.mark.parametrize(
    "distance",
    [0, -1, float("inf"), float("nan"), True],
)
def test_rejects_invalid_distance(distance):
    with pytest.raises(ValueError):
        analyze_debris_clusters_facilities(
            ".", distance_m=distance
        )