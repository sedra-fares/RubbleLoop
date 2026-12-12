
"""Tests for MCP spatial analysis wrappers."""

import json
from pyproj import CRS as PyprojCRS
from rasterio.crs import CRS as RasterioCRS
import pytest
from rubbleloop.mcp_server import analysis_tools
import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

def test_get_debris_statistics(monkeypatch):
    expected = {
        "total_cells": 10,
        "known_cells": 8,
        "missing_cells": 2,
        "total_known_debris_tonnes": 5000.0,
    }

    def mock_analysis(repository_root):
        assert repository_root == analysis_tools.PROJECT_ROOT
        return expected

    monkeypatch.setattr(
        analysis_tools,
        "analyze_debris_distribution",
        mock_analysis,
    )

    result = analysis_tools.get_debris_statistics()

    assert result == expected


def test_json_safe_non_finite_values():
    result = analysis_tools._json_safe({
        "mean": float("nan"),
        "maximum": float("inf"),
        "minimum": float("-inf"),
        "nested": {
            "values": [1.0, float("nan"), 0.0]
        },
    })

    assert result == {
        "mean": None,
        "maximum": None,
        "minimum": None,
        "nested": {
            "values": [1.0, None, 0.0]
        },
    }

    json.dumps(result, allow_nan=False)


def test_json_safe_preserves_valid_values():
    expected = {
        "total": 5000.0,
        "missing_cells": 2,
        "zero_cells": 0,
        "crs": "EPSG:32636",
        "unknown": None,
    }

    assert analysis_tools._json_safe(expected) == expected


@pytest.fixture
def mock_area_analysis(monkeypatch):
    result = {
        "debris_by_locality": [
            {"locality_code": "001", "debris_tonnes": 100.0},
            {"locality_code": "002", "debris_tonnes": 300.0},
            {"locality_code": "003", "debris_tonnes": 200.0},
        ],
        "debris_by_neighborhood": [
            {"neighborhood_code": "101", "debris_tonnes": 50.0},
            {"neighborhood_code": "102", "debris_tonnes": 80.0},
        ],
    }

    monkeypatch.setattr(
        analysis_tools,
        "analyze_debris_quantity_by_locality_neighborhood",
        lambda root: result,
    )


def test_debris_locality_ranking(mock_area_analysis):
    result = analysis_tools.get_debris_by_area(
        "locality", limit=2
    )

    assert result["total_available_areas"] == 3
    assert result["returned_areas"] == 2
    assert result["results"][0]["locality_code"] == "002"
    assert result["results"][1]["locality_code"] == "003"


def test_debris_specific_locality(mock_area_analysis):
    result = analysis_tools.get_debris_by_area(
        "locality", area_code="001"
    )

    assert result["returned_areas"] == 1
    assert result["results"][0]["debris_tonnes"] == 100.0


def test_debris_neighborhood_ranking(mock_area_analysis):
    result = analysis_tools.get_debris_by_area(
        "neighborhood", limit=1
    )

    assert result["returned_areas"] == 1
    assert result["results"][0]["neighborhood_code"] == "102"


def test_debris_unknown_area(mock_area_analysis):
    with pytest.raises(ValueError, match="No locality found"):
        analysis_tools.get_debris_by_area(
            "locality", area_code="999"
        )


def test_debris_invalid_area_type():
    with pytest.raises(ValueError, match="Invalid area_type"):
        analysis_tools.get_debris_by_area("invalid")


@pytest.mark.parametrize("limit", [0, -1, 194])
def test_debris_invalid_limit(limit):
    with pytest.raises(ValueError, match="limit must be"):
        analysis_tools.get_debris_by_area(
            "locality", limit=limit
        )


def test_debris_response_metadata(mock_area_analysis):
    result = analysis_tools.get_debris_by_area("locality")

    assert result["unit"] == "metric tonnes"
    assert result["source"] == "UNEP July 2025"
    assert len(result["limitations"]) == 3

    json.dumps(result, allow_nan=False)


@pytest.fixture
def mock_building_analysis(monkeypatch):
    result = {
        "total_buildings": 100,
        "damage_class_distribution": [
            {"damage_class": 1, "building_count": 60},
            {"damage_class": 2, "building_count": 40},
        ],
        "governorate_distribution": [
            {"category": "Gaza", "building_count": 100},
        ],
        "municipality_distribution": [
            {"category": "Jabalya", "building_count": 100},
        ],
        "damage_by_governorate": [
            {
                "governorate": "Gaza",
                "damage_class": 1,
                "building_count": 60,
            },
            {
                "governorate": "Gaza",
                "damage_class": 2,
                "building_count": 40,
            },
        ],
        "damage_by_municipality": [
            {
                "municipality": "Jabalya",
                "damage_class": 1,
                "building_count": 100,
            },
        ],
    }

    monkeypatch.setattr(
        analysis_tools,
        "analyze_building_damage_distribution",
        lambda root: result,
    )


@pytest.mark.parametrize(
    "group_by",
    ["damage_class", "governorate", "municipality"],
)
def test_building_damage_distribution(
    mock_building_analysis, group_by
):
    result = analysis_tools.get_building_damage(group_by)

    assert result["selected_feature_count"] == 100
    assert result["group_by"] == group_by
    assert result["source"] == "UNOSAT"

    json.dumps(result, allow_nan=False)


def test_building_damage_area_filter(mock_building_analysis):
    result = analysis_tools.get_building_damage(
        "governorate", area_name="gaza"
    )

    assert result["selected_feature_count"] == 100
    assert len(result["results"]) == 2


def test_building_damage_unknown_area(mock_building_analysis):
    with pytest.raises(ValueError, match="Area not found"):
        analysis_tools.get_building_damage(
            "municipality", area_name="Unknown"
        )


def test_building_damage_invalid_group():
    with pytest.raises(ValueError, match="Invalid group_by"):
        analysis_tools.get_building_damage("invalid")


def test_building_damage_invalid_filter():
    with pytest.raises(ValueError, match="area_name requires"):
        analysis_tools.get_building_damage(
            "damage_class", area_name="Gaza"
        )


@pytest.fixture
def mock_clustering_analysis(monkeypatch):
    def mock_analysis(root, *, eps, min_samples):
        assert root == analysis_tools.PROJECT_ROOT

        return {
            "algorithm": "DBSCAN",
            "crs": "EPSG:32636",
            "eps": eps,
            "min_samples": min_samples,
            "total_cells": 30,
            "cluster_count": 3,
            "noise_cells": 5,
            "clusters": [
                {
                    "cluster_id": 1,
                    "total_known_debris_tonnes": 100.0,
                },
                {
                    "cluster_id": 2,
                    "total_known_debris_tonnes": 500.0,
                },
                {
                    "cluster_id": 3,
                    "total_known_debris_tonnes": 300.0,
                },
            ],
            "assignments": [],
        }

    monkeypatch.setattr(
        analysis_tools,
        "analyze_debris_clustering",
        mock_analysis,
    )


def test_debris_cluster_ranking(mock_clustering_analysis):
    result = analysis_tools.get_debris_clusters(limit=2)

    assert result["cluster_count"] == 3
    assert result["returned_clusters"] == 2
    assert result["clusters"][0]["cluster_id"] == 2
    assert result["clusters"][1]["cluster_id"] == 3
    assert "assignments" not in result

    json.dumps(result, allow_nan=False)


def test_debris_cluster_parameters(mock_clustering_analysis):
    result = analysis_tools.get_debris_clusters(
        eps=500.0, min_samples=10
    )

    assert result["eps"] == 500.0
    assert result["min_samples"] == 10


@pytest.mark.parametrize(
    "eps", [0, -1, float("nan"), float("inf")]
)
def test_debris_cluster_invalid_eps(eps):
    with pytest.raises(ValueError, match="eps must be"):
        analysis_tools.get_debris_clusters(eps=eps)


@pytest.mark.parametrize("min_samples", [0, -1])
def test_debris_cluster_invalid_samples(min_samples):
    with pytest.raises(ValueError, match="min_samples must be"):
        analysis_tools.get_debris_clusters(
            min_samples=min_samples
        )


@pytest.mark.parametrize("limit", [0, -1, 101])
def test_debris_cluster_invalid_limit(limit):
    with pytest.raises(ValueError, match="limit must be"):
        analysis_tools.get_debris_clusters(limit=limit)


def test_json_safe_spatial_attributes():
    result = analysis_tools._json_safe({
        "date": pd.Timestamp("2025-07-08"),
        "missing": pd.NA,
        "missing_date": pd.NaT,
        "integer": np.int64(5),
        "number": np.float64(2.5),
    })

    assert result == {
        "date": "2025-07-08T00:00:00",
        "missing": None,
        "missing_date": None,
        "integer": 5,
        "number": 2.5,
    }

    json.dumps(result, allow_nan=False)


@pytest.fixture
def mock_proximity_analysis(monkeypatch):
    debris = gpd.GeoDataFrame(
        {"debris_0725": [100.0, 0.0, float("nan")]},
        geometry=[
            Point(0, 0),
            Point(1000, 1000),
            Point(2000, 2000),
        ],
        crs="EPSG:32636",
    )

    target = gpd.GeoDataFrame(
        {"name": ["School", "Hospital", "Clinic"]},
        geometry=[
            Point(10, 10),
            Point(20, 20),
            Point(1000, 1000),
        ],
        crs="EPSG:32636",
    )

    def mock_load(root, layer, **kwargs):
        if layer == "unep_debris_gaza":
            return debris.copy()

        return target.copy()

    monkeypatch.setattr(
        analysis_tools,
        "load_vector_layer",
        mock_load,
    )


def test_nearby_features(mock_proximity_analysis):
    result = analysis_tools.find_nearby_features(
        "critical_facility_points_gaza",
        distance_m=100,
        limit=1,
    )

    assert result["total_target_features"] == 3
    assert result["matched_features"] == 2
    assert result["returned_features"] == 1
    assert "geometry" not in result["results"][0]

    json.dumps(result, allow_nan=False)


def test_nearby_invalid_layer():
    with pytest.raises(ValueError, match="Unsupported target"):
        analysis_tools.find_nearby_features("invalid")


@pytest.mark.parametrize(
    "distance", [0, -1, float("nan"), float("inf")]
)
def test_nearby_invalid_distance(distance):
    with pytest.raises(ValueError, match="distance_m must be"):
        analysis_tools.find_nearby_features(
            "critical_facility_points_gaza",
            distance_m=distance,
        )


@pytest.mark.parametrize("limit", [0, -1, 101])
def test_nearby_invalid_limit(limit):
    with pytest.raises(ValueError, match="limit must be"):
        analysis_tools.find_nearby_features(
            "critical_facility_points_gaza",
            limit=limit,
        )


def test_road_damage_wrapper(monkeypatch):
    roads = object()
    buildings = object()
    analysis = object()

    monkeypatch.setattr(
        analysis_tools,
        "load_road_and_building_layers",
        lambda root: (roads, buildings),
    )

    def mock_analysis(r, b, distance):
        assert r is roads
        assert b is buildings
        assert distance == 100
        return analysis

    monkeypatch.setattr(
        analysis_tools,
        "analyze_road_proximity_damage",
        mock_analysis,
    )

    monkeypatch.setattr(
        analysis_tools,
        "summarize_road_damage",
        lambda result: {
            "total_road_segments": 10,
            "total_road_length_m": 500.0,
            "total_nearby_buildings": 25,
            "by_road_type": [],
            "by_damage_code": [
                {"road_damage_code": float("nan")}
            ],
        },
    )

    result = analysis_tools.get_road_damage(100)

    assert result["total_road_segments"] == 10
    assert result["total_road_length_m"] == 500.0
    assert result["total_nearby_buildings"] == 25
    assert result["length_unit"] == "metres"
    assert result["by_damage_code"][0]["road_damage_code"] is None

    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize(
    "distance", [0, -1, float("nan"), float("inf")]
)
def test_road_damage_invalid_distance(distance):
    with pytest.raises(ValueError, match="distance_m must be"):
        analysis_tools.get_road_damage(distance)


@pytest.mark.parametrize(
    "crs",
    [
        PyprojCRS.from_epsg(4326),
        RasterioCRS.from_epsg(4326),
    ],
)
def test_json_safe_crs(crs):
    result = analysis_tools._json_safe(crs)

    assert result == "EPSG:4326"
    json.dumps(result, allow_nan=False)


@pytest.fixture
def mock_residential_analyses(monkeypatch):
    residential = {
        "total_residential_areas": 2,
        "exposure_by_residential_area": [
            {
                "osm_id": "101",
                "name": "",
                "exposed_site_count": 20,
            },
            {
                "osm_id": "102",
                "name": "",
                "exposed_site_count": 50,
            },
        ],
    }

    population = {
        "total_residential_zones": 2,
        "population_raster_crs": RasterioCRS.from_epsg(4326),
        "total_estimated_population": 1500.0,
        "population_by_residential_area": [
            {
                "osm_id": "101",
                "estimated_population": 1000.0,
            },
            {
                "osm_id": "102",
                "estimated_population": 500.0,
            },
        ],
    }

    weights = {
        "building_damage": 40,
        "debris": 30,
        "population_exposure": 20,
        "critical_facilities_proximity": 10,
    }

    priority = {
        "summary": {"total_residential_areas": 2},
        "weights": weights,
        "priority_by_residential_area": [
            {
                "osm_id": "101",
                "name": "",
                "building_damage_score": 50.0,
                "debris_score": 50.0,
                "population_exposure_score": 50.0,
                "critical_facilities_proximity_score": 50.0,
                "final_priority_score": 50.0,
                "priority_rank": 2,
            },
            {
                "osm_id": "102",
                "name": "",
                "building_damage_score": 80.0,
                "debris_score": 80.0,
                "population_exposure_score": 80.0,
                "critical_facilities_proximity_score": 80.0,
                "final_priority_score": 80.0,
                "priority_rank": 1,
            },
        ],
    }

    monkeypatch.setattr(
        analysis_tools,
        "analyze_residential_exposure",
        lambda root: residential,
    )

    monkeypatch.setattr(
        analysis_tools,
        "analyze_population_exposure",
        lambda root: population,
    )

    monkeypatch.setattr(
        analysis_tools,
        "analyze_priority_scoring",
        lambda root: priority,
    )


@pytest.mark.parametrize(
    "tool_name,expected_id",
    [
        ("get_residential_exposure", "102"),
        ("get_population_exposure", "101"),
        ("get_priority_ranking", "102"),
    ],
)
def test_residential_tool_ranking(
    mock_residential_analyses, tool_name, expected_id
):
    tool = getattr(analysis_tools, tool_name)
    result = tool(limit=1)

    assert result["returned_areas"] == 1
    assert result["results"][0]["osm_id"] == expected_id
    assert result["limitations"]

    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize(
    "tool_name",
    [
        "get_residential_exposure",
        "get_population_exposure",
        "get_priority_ranking",
    ],
)
def test_residential_tool_area_filter(
    mock_residential_analyses, tool_name
):
    tool = getattr(analysis_tools, tool_name)
    result = tool(osm_id="101")

    assert result["returned_areas"] == 1
    assert result["results"][0]["osm_id"] == "101"


@pytest.mark.parametrize(
    "tool_name",
    [
        "get_residential_exposure",
        "get_population_exposure",
        "get_priority_ranking",
    ],
)
def test_residential_tool_unknown_area(
    mock_residential_analyses, tool_name
):
    tool = getattr(analysis_tools, tool_name)

    with pytest.raises(
        ValueError, match="Residential area not found"
    ):
        tool(osm_id="999")


@pytest.mark.parametrize(
    "tool_name",
    [
        "get_residential_exposure",
        "get_population_exposure",
        "get_priority_ranking",
    ],
)
@pytest.mark.parametrize("limit", [0, -1, 101])
def test_residential_tool_invalid_limit(tool_name, limit):
    tool = getattr(analysis_tools, tool_name)

    with pytest.raises(ValueError, match="limit must be"):
        tool(limit=limit)


def test_priority_weights(mock_residential_analyses):
    result = analysis_tools.get_priority_ranking()

    assert sum(result["weights"].values()) == 100
    assert result["weights"]["building_damage"] == 40
    assert result["weights"]["debris"] == 30
    assert result["weights"]["population_exposure"] == 20
    assert result["weights"]["critical_facilities_proximity"] == 10

    assert result["results"][0]["priority_rank"] == 1


def test_population_crs_metadata(mock_residential_analyses):
    result = analysis_tools.get_population_exposure()

    assert result["summary"]["population_raster_crs"] == "EPSG:4326"
    assert result["summary"]["total_estimated_population"] == 1500.0
    assert result["unit"] == "estimated people"

