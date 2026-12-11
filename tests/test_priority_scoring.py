"""Tests for multi-criteria priority scoring analysis."""

import geopandas as gpd
import pytest
from shapely.geometry import box

from rubbleloop.analysis.priority_scoring import (
    analyze_priority_scoring,
)


def sample_residential():
    return gpd.GeoDataFrame(
        {
            "osm_id": ["r1", "r2"],
            "fclass": ["residential", "residential"],
            "name": ["Area A", "Area B"],
        },
        geometry=[
            box(0, 0, 10, 10),
            box(20, 20, 30, 30),
        ],
        crs="EPSG:32636",
    )


def sample_buildings():
    return gpd.GeoDataFrame(
        {
            "OBJECTID": [101, 102, 103],
            "Main_Damage_Site_Class_13": [1, 2, 3],
        },
        geometry=[
            box(1, 1, 2, 2),
            box(3, 3, 4, 4),
            box(21, 21, 22, 22),
        ],
        crs="EPSG:32636",
    )


def sample_debris():
    return gpd.GeoDataFrame(
        {"debris_0725": [100.0, 500.0]},
        geometry=[
            box(1, 1, 5, 5),
            box(21, 21, 25, 25),
        ],
        crs="EPSG:32636",
    )


def sample_population():
    return [
        {
            "osm_id": "r1",
            "estimated_population": 100.0,
        },
        {
            "osm_id": "r2",
            "estimated_population": 500.0,
        },
    ]


def sample_facilities():
    return gpd.GeoDataFrame(
        {
            "facility_category": ["healthcare", "education"],
        },
        geometry=[
            box(2, 2, 3, 3).centroid,
            box(25, 25, 26, 26).centroid,
        ],
        crs="EPSG:32636",
    )


def mock_layers(monkeypatch):
    residential = sample_residential()
    buildings = sample_buildings()
    debris = sample_debris()
    facilities = sample_facilities()
    population = sample_population()

    def mock_load(repository_root, layer_name, columns=None):
        layers = {
            "residential_areas_gaza": residential,
            "unosat_buildings_gaza": buildings,
            "unep_debris_gaza": debris,
            "critical_facility_points_gaza": facilities,
        }

        if layer_name not in layers:
            raise ValueError(f"Unexpected layer: {layer_name}")

        layer = layers[layer_name]

        if columns is not None:
            return layer[columns].copy()

        return layer.copy()

    monkeypatch.setattr(
        "rubbleloop.analysis.priority_scoring.load_vector_layer",
        mock_load,
    )

    monkeypatch.setattr(
        "rubbleloop.analysis.priority_scoring.analyze_population_exposure",
        lambda repository_root: {
            "population_by_residential_area": population,
        },
    )


def test_priority_scores_are_between_zero_and_one_hundred(monkeypatch):
    mock_layers(monkeypatch)

    result = analyze_priority_scoring(".")

    scores = [
        item["priority_score"]
        for item in result["priority_by_residential_area"]
    ]

    assert all(0 <= score <= 100 for score in scores)


def test_priority_results_are_sorted_descending(monkeypatch):
    mock_layers(monkeypatch)

    result = analyze_priority_scoring(".")

    scores = [
        item["priority_score"]
        for item in result["priority_by_residential_area"]
    ]

    assert scores == sorted(scores, reverse=True)


def test_priority_ranks_are_sequential(monkeypatch):
    mock_layers(monkeypatch)

    result = analyze_priority_scoring(".")

    ranks = [
        item["priority_rank"]
        for item in result["priority_by_residential_area"]
    ]

    assert ranks == list(range(1, len(ranks) + 1))


def test_priority_result_contains_all_criteria(monkeypatch):
    mock_layers(monkeypatch)

    result = analyze_priority_scoring(".")

    area = result["priority_by_residential_area"][0]

    assert "building_damage_score" in area
    assert "debris_score" in area
    assert "population_score" in area
    assert "critical_facility_score" in area
    assert "priority_score" in area


def test_priority_weights_sum_to_one_hundred(monkeypatch):
    mock_layers(monkeypatch)

    result = analyze_priority_scoring(".")

    weights = result["weights"]

    assert sum(weights.values()) == pytest.approx(100.0)


def test_inputs_are_not_modified(monkeypatch):
    residential = sample_residential()
    buildings = sample_buildings()
    debris = sample_debris()
    facilities = sample_facilities()

    originals = [
        residential.copy(),
        buildings.copy(),
        debris.copy(),
        facilities.copy(),
    ]

    mock_layers(monkeypatch)

    analyze_priority_scoring(".")

    assert residential.equals(originals[0])
    assert buildings.equals(originals[1])
    assert debris.equals(originals[2])
    assert facilities.equals(originals[3])