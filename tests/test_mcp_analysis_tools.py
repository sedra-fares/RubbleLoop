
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
        "layer": "unep_debris_gaza",
        "crs": "EPSG:32636",
        "zero_cells": 0,
        "positive_cells": 8,
        "partially_outside_boundary_cells": 0,
        "mean_debris_tonnes": 625.0,
        "median_debris_tonnes": 625.0,
        "std_debris_tonnes": 0.0,
        "min_debris_tonnes": 625.0,
        "max_debris_tonnes": 625.0,
        "percentiles": {
            "25": 625.0,
            "50": 625.0,
            "75": 625.0,
        },
    }

    def mock_analysis(repository_root):
        assert repository_root == analysis_tools.PROJECT_ROOT
        return expected

    monkeypatch.setattr(
        analysis_tools,
        "analyze_debris_distribution",
        mock_analysis,
    )

    result = analysis_tools.get_debris_statistics().model_dump(mode="json")

    metadata = result.pop("spatial_metadata")
    assert metadata["metrics"][0]["value"] == 5000.0
    assert metadata["feature_refs"] == []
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
            {'locality_code': '001', 'NAMEEN': 'Test area 001', 'debris_tonnes': 100.0, 'area_km2': 1.0, 'intersecting_debris_cells': 2, 'debris_intersection_area_m2': 10000.0, 'debris_tonnes_per_km2': 100.0},
            {'locality_code': '002', 'NAMEEN': 'Test area 002', 'debris_tonnes': 300.0, 'area_km2': 1.0, 'intersecting_debris_cells': 2, 'debris_intersection_area_m2': 10000.0, 'debris_tonnes_per_km2': 300.0},
            {'locality_code': '003', 'NAMEEN': 'Test area 003', 'debris_tonnes': 200.0, 'area_km2': 1.0, 'intersecting_debris_cells': 2, 'debris_intersection_area_m2': 10000.0, 'debris_tonnes_per_km2': 200.0},
        ],
        "debris_by_neighborhood": [
            {'neighborhood_code': '101', 'Neighbourh': 'Test area 101', 'debris_tonnes': 50.0, 'area_km2': 1.0, 'intersecting_debris_cells': 2, 'debris_intersection_area_m2': 10000.0, 'debris_tonnes_per_km2': 50.0},
            {'neighborhood_code': '102', 'Neighbourh': 'Test area 102', 'debris_tonnes': 80.0, 'area_km2': 1.0, 'intersecting_debris_cells': 2, 'debris_intersection_area_m2': 10000.0, 'debris_tonnes_per_km2': 80.0},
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
    ).model_dump(mode="json")

    assert result["total_available_areas"] == 3
    assert result["returned_areas"] == 2
    assert result["results"][0]["locality_code"] == "002"
    assert result["results"][1]["locality_code"] == "003"


def test_debris_specific_locality(mock_area_analysis):
    result = analysis_tools.get_debris_by_area(
        "locality", area_code="001"
    ).model_dump(mode="json")

    assert result["returned_areas"] == 1
    assert result["results"][0]["debris_tonnes"] == 100.0


def test_debris_neighborhood_ranking(mock_area_analysis):
    result = analysis_tools.get_debris_by_area(
        "neighborhood", limit=1
    ).model_dump(mode="json")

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
    result = analysis_tools.get_debris_by_area("locality").model_dump(mode="json")

    assert result["unit"] == "metric tonnes"
    assert result["source"] == "UNEP July 2025"
    assert len(result["limitations"]) == 3
    estimated = [
        item for item in result["spatial_metadata"]["metrics"]
        if item.get("comparison_group") == "estimated_debris_by_area"
    ]
    assert [item["value"] for item in estimated] == [300.0, 200.0, 100.0]
    assert all(item["unit"] == "metric tonnes" for item in estimated)

    json.dumps(result, allow_nan=False)


@pytest.fixture
def mock_building_analysis(monkeypatch):
    result = {
        "total_buildings": 100,
        "damage_class_distribution": [
            {"damage_class": 1, "building_count": 60, "damage_label": "Destroyed", "percentage": 60.0},
            {"damage_class": 2, "building_count": 40, "damage_label": "Severe damage", "percentage": 40.0},
        ],
        "governorate_distribution": [
            {"category": "Gaza", "building_count": 100, "percentage": 100.0},
        ],
        "municipality_distribution": [
            {"category": "Jabalya", "building_count": 100, "percentage": 100.0},
        ],
        "damage_by_governorate": [
            {
                "governorate": "Gaza",
                "damage_class": 1,
                "damage_label": "Destroyed",
                "building_count": 60,
            },
            {
                "governorate": "Gaza",
                "damage_class": 2,
                "damage_label": "Severe damage",
                "building_count": 40,
            },
        ],
        "damage_by_municipality": [
            {
                "municipality": "Jabalya",
                "damage_class": 1,
                "damage_label": "Destroyed",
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
    result = analysis_tools.get_building_damage(group_by).model_dump(mode="json")

    assert result["selected_feature_count"] == 100
    assert result["group_by"] == group_by
    assert result["source"] == "UNOSAT"

    if group_by == "damage_class":
        metrics = [
            item for item in result["spatial_metadata"]["metrics"]
            if item.get("comparison_group") == "building_damage_records_by_category"
        ]
        assert [item["value"] for item in metrics] == [60, 40]

    assert not result["spatial_metadata"]["feature_refs"]
    assert any(
        "building geometries are unavailable" in limitation
        for limitation in result["spatial_metadata"]["limitations"]
    )
    json.dumps(result, allow_nan=False)


def test_building_damage_area_filter(mock_building_analysis):
    result = analysis_tools.get_building_damage(
        "governorate", area_name="gaza"
    ).model_dump(mode="json")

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
                    "cell_count": 5,
                    "known_debris_cells": 5,
                    "missing_debris_cells": 0,
                    "mean_debris_tonnes": 20.0,
                },
                {
                    "cluster_id": 2,
                    "total_known_debris_tonnes": 500.0,
                    "cell_count": 10,
                    "known_debris_cells": 10,
                    "missing_debris_cells": 0,
                    "mean_debris_tonnes": 50.0,
                },
                {
                    "cluster_id": 3,
                    "total_known_debris_tonnes": 300.0,
                    "cell_count": 10,
                    "known_debris_cells": 10,
                    "missing_debris_cells": 0,
                    "mean_debris_tonnes": 30.0,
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
    result = analysis_tools.get_debris_clusters(limit=2).model_dump(mode="json")

    assert result["cluster_count"] == 3
    assert result["returned_clusters"] == 2
    assert result["clusters"][0]["cluster_id"] == 2
    assert result["clusters"][1]["cluster_id"] == 3
    assert "assignments" not in result

    json.dumps(result, allow_nan=False)


def test_debris_cluster_parameters(mock_clustering_analysis):
    result = analysis_tools.get_debris_clusters(
        eps=500.0, min_samples=10
    ).model_dump(mode="json")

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
        index=[81, 93, 15],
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
    ).model_dump(mode="json")

    assert result["spatial_metadata"]["feature_refs"][0]["feature_ids"] == ["81"]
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
    analysis = pd.DataFrame({"OBJECTID": list(range(10, 20))})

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
                {
                    "road_damage_code": float("nan"),
                    "road_count": 10,
                    "total_length_m": 500.0,
                    "nearby_buildings": 25,
                }
            ],
        },
    )

    result = analysis_tools.get_road_damage(100).model_dump(mode="json")

    assert result["total_road_segments"] == 10
    assert result["total_road_length_m"] == 500.0
    assert result["total_nearby_buildings"] == 25
    assert result["length_unit"] == "metres"
    assert result["by_damage_code"][0]["road_damage_code"] is None
    reference, = result["spatial_metadata"]["feature_refs"]
    assert reference["layer_name"] == "road_damage_proximity"
    assert reference["id_field"] == "OBJECTID"
    assert reference["feature_ids"] == [str(value) for value in range(10, 20)]
    assert reference["distance_m"] == 100
    profile, = [
        profile for profile in result["spatial_metadata"]["map_profiles"]
        if profile.get("layer_index") == 0
    ]
    assert profile["label"] == "Road damage and building proximity"
    metrics = result["spatial_metadata"]["metrics"]
    assert any(
        item.get("comparison_group") == "road_length_by_damage_code"
        and item["value"] == 500.0
        for item in metrics
    )
    assert all(
        item.get("comparison_group") != "road_length"
        for item in metrics
    )

    json.dumps(result, allow_nan=False)


def test_road_damage_map_reference_limit_is_explicit(monkeypatch):
    roads = pd.DataFrame({"OBJECTID": range(5001)})
    monkeypatch.setattr(
        analysis_tools,
        "load_road_and_building_layers",
        lambda root: (None, None),
    )
    monkeypatch.setattr(
        analysis_tools,
        "analyze_road_proximity_damage",
        lambda *args: roads,
    )
    monkeypatch.setattr(
        analysis_tools,
        "summarize_road_damage",
        lambda result: {
            "total_road_segments": 5001,
            "total_road_length_m": 1000.0,
            "total_nearby_buildings": 0,
            "by_road_type": [],
            "by_damage_code": [],
        },
    )

    result = analysis_tools.get_road_damage().model_dump(mode="json")
    reference, = result["spatial_metadata"]["feature_refs"]
    profile, = result["spatial_metadata"]["map_profiles"]

    assert len(reference["feature_ids"]) == 5000
    assert reference["feature_ids"][0] == "0"
    assert reference["feature_ids"][-1] == "4999"
    assert profile["truncated"] is True
    assert any(
        "first 5,000 road segments" in note
        for note in result["spatial_metadata"]["limitations"]
    )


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
        "residential_layer": "residential_areas_gaza",
        "buildings_layer": "unosat_buildings_gaza",
        "total_residential_area_km2": 2.0,
        "total_unosat_damage_sites": 100,
        "exposed_damage_sites": 70,
        "residential_areas_with_exposure": 2,
        "damage_class_distribution": [
            {
                "damage_class": "Destroyed",
                "count": 70,
                "percentage": 100.0,
            }
        ],
        "exposure_by_residential_area": [
            {
                "osm_id": "101",
                "name": "",
                "exposed_site_count": 20,
                "area_km2": 1.0,
            },
            {
                "osm_id": "102",
                "name": "",
                "exposed_site_count": 50,
                "area_km2": 1.0,
            },
        ],
    }

    population = {
        "total_residential_zones": 2,
        "layer": "residential_areas_gaza",
        "zonal_method": "pixel_center",
        "sensitivity_method": "all_touched",
        "all_touched_total_estimated_population": 1800.0,
        "population_raster_crs": RasterioCRS.from_epsg(4326),
        "total_estimated_population": 1500.0,
        "population_by_residential_area": [
            {
                "osm_id": "101",
                "estimated_population": 1000.0,
                "name": None,
                "fclass": "residential",
                "valid_pixel_count": 10,
                "zero_population_pixel_count": 0,
                "nodata_pixel_count": 0,
                "all_touched_estimated_population": 1200.0,
                "all_touched_valid_pixel_count": 12,
            },
            {
                "osm_id": "102",
                "estimated_population": 500.0,
                "name": None,
                "fclass": "residential",
                "valid_pixel_count": 10,
                "zero_population_pixel_count": 0,
                "nodata_pixel_count": 0,
                "all_touched_estimated_population": 600.0,
                "all_touched_valid_pixel_count": 12,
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
        "summary": {
            "total_residential_areas": 2,
            "weights": weights,
            "score_scale": {"minimum": 0, "maximum": 100},
            "ranking_order": "descending",
            "average_priority_score": 65.0,
        },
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
    result = tool(limit=1).model_dump(mode="json")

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
    result = tool(osm_id="101").model_dump(mode="json")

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
    result = analysis_tools.get_priority_ranking().model_dump(mode="json")

    assert sum(result["weights"].values()) == 100
    assert result["weights"]["building_damage"] == 40
    assert result["weights"]["debris"] == 30
    assert result["weights"]["population_exposure"] == 20
    assert result["weights"]["critical_facilities_proximity"] == 10

    assert result["results"][0]["priority_rank"] == 1


def test_population_crs_metadata(mock_residential_analyses):
    result = analysis_tools.get_population_exposure().model_dump(mode="json")

    assert result["summary"]["population_raster_crs"] == "EPSG:4326"
    assert result["summary"]["total_estimated_population"] == 1500.0
    assert result["unit"] == "estimated people"


@pytest.fixture
def mock_residential_debris_analysis(monkeypatch):
    data = gpd.GeoDataFrame(
        {
            "osm_id": ["101", "102", "103"],
            "name": ["Area A", "Area B", None],
            "residential_area_km2": [2.0, 0.5, 1.0],
            "allocated_debris_tonnes": [200.0, 150.0, 0.0],
            "debris_tonnes_per_km2": [100.0, 300.0, 0.0],
            "debris_cell_count": [5, 3, 0],
        },
        geometry=[
            Point(0, 0),
            Point(100, 100),
            Point(200, 200),
        ],
        crs="EPSG:32636",
    )

    monkeypatch.setattr(
        analysis_tools,
        "analyze_residential_debris_exposure",
        lambda root: data.copy(),
    )


@pytest.mark.parametrize(
    "rank_by, expected_ids",
    [
        ("allocated_debris_tonnes", ["101", "102", "103"]),
        ("debris_tonnes_per_km2", ["102", "101", "103"]),
    ],
)
def test_residential_debris_ranking(
    mock_residential_debris_analysis,
    rank_by,
    expected_ids,
):
    result = analysis_tools.get_residential_debris_exposure(
        rank_by=rank_by
    ).model_dump(mode="json")

    assert [
        row["osm_id"] for row in result["results"]
    ] == expected_ids

    assert [
        row["rank"] for row in result["results"]
    ] == [1, 2, 3]

    assert result["rank_by"] == rank_by


def test_residential_debris_limit(
    mock_residential_debris_analysis,
):
    result = analysis_tools.get_residential_debris_exposure(
        limit=1
    ).model_dump(mode="json")

    assert result["returned_areas"] == 1
    assert result["summary"]["total_residential_areas"] == 3
    assert result["results"][0]["osm_id"] == "101"


def test_residential_debris_area_filter(
    mock_residential_debris_analysis,
):
    result = analysis_tools.get_residential_debris_exposure(
        osm_id="102"
    ).model_dump(mode="json")

    assert result["returned_areas"] == 1
    assert result["results"][0]["osm_id"] == "102"
    assert result["results"][0]["rank"] == 2
    assert result["results"][0]["allocated_debris_tonnes"] == 150.0


def test_residential_debris_metadata(
    mock_residential_debris_analysis,
):
    result = analysis_tools.get_residential_debris_exposure(
    ).model_dump(mode="json")

    assert result["summary"]["total_allocated_debris_tonnes"] == 350.0
    assert result["units"]["allocated_debris_tonnes"] == "metric tonnes"
    assert result["limitations"]

    for row in result["results"]:
        assert "geometry" not in row

    json.dumps(result, allow_nan=False)


def test_residential_debris_missing_name(
    mock_residential_debris_analysis,
):
    result = analysis_tools.get_residential_debris_exposure(
        osm_id="103"
    ).model_dump(mode="json")

    assert result["results"][0]["name"] is None
    assert result["results"][0]["allocated_debris_tonnes"] == 0.0


def test_residential_debris_unknown_area(
    mock_residential_debris_analysis,
):
    with pytest.raises(ValueError, match="Unknown residential area"):
        analysis_tools.get_residential_debris_exposure(
            osm_id="999"
        )


@pytest.mark.parametrize("limit", [0, -1, 101, True, 1.5])
def test_residential_debris_invalid_limit(limit):
    with pytest.raises(ValueError, match="limit must be"):
        analysis_tools.get_residential_debris_exposure(
            limit=limit
        )


def test_residential_debris_invalid_ranking():
    with pytest.raises(ValueError, match="Invalid ranking criterion"):
        analysis_tools.get_residential_debris_exposure(
            rank_by="invalid"
        )


@pytest.fixture
def population_near_debris_mock(monkeypatch):
    import geopandas as gpd
    from shapely.geometry import box
    from rubbleloop.mcp_server import analysis_tools

    calls = []

    def fake_analysis(repository_root, distance_m):
        calls.append(distance_m)

        return gpd.GeoDataFrame(
            {
                "layer": ["unep_debris_gaza"],
                "distance_m": [float(distance_m)],
                "debris_cells": [10],
                "buffered_area_km2": [2.5],
                "estimated_population": [1000.5],
                "valid_pixel_count": [100],
                "zero_population_pixel_count": [5],
                "nodata_pixel_count": [10],
                "all_touched_estimated_population": [1100.5],
                "all_touched_valid_pixel_count": [110],
            },
            geometry=[box(0, 0, 100, 100)],
            crs="EPSG:32636",
        )

    monkeypatch.setattr(
        analysis_tools,
        "analyze_population_near_debris",
        fake_analysis,
    )

    return calls


def test_population_near_debris_default_distance(
    population_near_debris_mock,
):
    from rubbleloop.mcp_server.analysis_tools import (
        get_population_near_debris,
    )

    result = get_population_near_debris()

    assert result.distance_m == 100.0
    assert population_near_debris_mock == [100.0]


def test_population_near_debris_custom_distance(
    population_near_debris_mock,
):
    from rubbleloop.mcp_server.analysis_tools import (
        get_population_near_debris,
    )

    result = get_population_near_debris(distance_m=500)

    assert result.distance_m == 500.0
    assert population_near_debris_mock == [500]


def test_population_near_debris_preserves_statistics(
    population_near_debris_mock,
):
    from rubbleloop.mcp_server.analysis_tools import (
        get_population_near_debris,
    )

    result = get_population_near_debris()

    assert result.debris_cells == 10
    assert result.buffered_area_km2 == 2.5
    assert result.estimated_population == 1000.5
    assert result.valid_pixel_count == 100
    assert result.zero_population_pixel_count == 5
    assert result.nodata_pixel_count == 10
    assert result.all_touched_estimated_population == 1100.5
    assert result.all_touched_valid_pixel_count == 110


def test_population_near_debris_output_metadata(
    population_near_debris_mock,
):
    from rubbleloop.mcp_server.analysis_tools import (
        get_population_near_debris,
    )
    from rubbleloop.mcp_server.schemas import (
        PopulationNearDebrisOutput,
    )

    result = get_population_near_debris()

    assert isinstance(result, PopulationNearDebrisOutput)
    assert result.unit == "people"
    assert result.zonal_method == "pixel_center"
    assert result.sensitivity_method == "all_touched"
    assert result.source
    assert result.limitations


def test_population_near_debris_json_serialization(
    population_near_debris_mock,
):
    import json
    from rubbleloop.mcp_server.analysis_tools import (
        get_population_near_debris,
    )

    result = get_population_near_debris()
    payload = result.model_dump(mode="json")

    assert "geometry" not in payload
    assert payload.pop("spatial_metadata")["feature_refs"][0]["distance_m"] == 100.0
    assert len(payload) == 15

    json.dumps(payload, allow_nan=False)


@pytest.mark.parametrize(
    "distance",
    [
        0,
        -100,
        True,
        "100",
        float("inf"),
        float("-inf"),
        float("nan"),
    ],
)
def test_population_near_debris_invalid_distance(
    distance,
    population_near_debris_mock,
):
    from rubbleloop.mcp_server.analysis_tools import (
        get_population_near_debris,
    )

    with pytest.raises(ValueError, match="distance_m"):
        get_population_near_debris(distance_m=distance)

    assert population_near_debris_mock == []


@pytest.fixture
def cluster_facility_analysis_mock(monkeypatch):
    from rubbleloop.mcp_server import analysis_tools

    def facility(name, distance):
        return {
            "name": name,
            "facility_type": "hospital",
            "facility_category": "healthcare",
            "distance_m": distance,
        }

    def cluster(cluster_id, facilities, nearest):
        return {
            "cluster_id": cluster_id,
            "debris_cell_count": 10,
            "nearby_facilities_count": len(facilities),
            "nearest_facility_distance_m": nearest["distance_m"],
            "nearest_facility": nearest,
            "nearby_facilities": facilities,
            "has_nearby_facilities": bool(facilities),
        }

    data = {
        "summary": {
            "total_clusters": 3,
            "total_facilities": 5,
            "clusters_with_nearby_facilities": 2,
            "clusters_without_nearby_facilities": 1,
            "distance_threshold_m": 1000.0,
            "analysis_crs": "EPSG:32636",
        },
        "cluster_facility_proximity": [
            cluster(
                2,
                [facility("Hospital A", 100.0)],
                facility("Hospital A", 100.0),
            ),
            cluster(
                1,
                [
                    facility("Hospital B", 300.0),
                    facility("Hospital C", 50.0),
                    facility("Hospital D", 150.0),
                ],
                facility("Hospital C", 50.0),
            ),
            cluster(
                3,
                [],
                facility("Hospital E", 1500.0),
            ),
        ],
    }

    calls = []

    def mock_analysis(**kwargs):
        calls.append(kwargs)
        data["summary"]["distance_threshold_m"] = kwargs["distance_m"]
        return data

    monkeypatch.setattr(
        analysis_tools,
        "analyze_debris_clusters_facilities",
        mock_analysis,
    )

    return analysis_tools, data, calls


def test_cluster_facility_default_parameters(
    cluster_facility_analysis_mock,
):
    tools, _, calls = cluster_facility_analysis_mock

    result = tools.get_cluster_facility_proximity()

    assert calls[0]["distance_m"] == 1000.0
    assert calls[0]["eps"] == 250.0
    assert calls[0]["min_samples"] == 5
    assert result.returned_clusters == 3


def test_cluster_facility_custom_parameters(
    cluster_facility_analysis_mock,
):
    tools, _, calls = cluster_facility_analysis_mock

    result = tools.get_cluster_facility_proximity(
        distance_m=500,
        eps=300,
        min_samples=4,
    )

    assert calls[0]["distance_m"] == 500
    assert calls[0]["eps"] == 300
    assert calls[0]["min_samples"] == 4
    assert result.distance_m == 500


def test_cluster_facility_ranking(
    cluster_facility_analysis_mock,
):
    tools, _, _ = cluster_facility_analysis_mock

    result = tools.get_cluster_facility_proximity()

    assert [r.cluster_id for r in result.results] == [1, 2, 3]


def test_cluster_facility_truncation(
    cluster_facility_analysis_mock,
):
    tools, _, _ = cluster_facility_analysis_mock

    result = tools.get_cluster_facility_proximity(
        limit=1,
        facility_limit=2,
    )

    assert result.returned_clusters == 1
    assert result.summary.total_clusters == 3
    assert result.total_cluster_facility_matches == 4

    first = result.results[0]

    assert first.nearby_facilities_count == 3
    assert first.returned_facilities == 2
    assert first.facilities_truncated is True

    assert [
        f.distance_m for f in first.nearby_facilities
    ] == [50.0, 150.0]


def test_cluster_facility_specific_cluster(
    cluster_facility_analysis_mock,
):
    tools, _, _ = cluster_facility_analysis_mock

    result = tools.get_cluster_facility_proximity(
        cluster_id=2,
    )

    assert result.returned_clusters == 1
    assert result.spatial_metadata.feature_refs[0].feature_ids == ["2"]
    assert result.results[0].cluster_id == 2
    assert result.results[0].facilities_truncated is False


def test_cluster_facility_unknown_cluster(
    cluster_facility_analysis_mock,
):
    tools, _, _ = cluster_facility_analysis_mock

    with pytest.raises(ValueError, match="not found"):
        tools.get_cluster_facility_proximity(
            cluster_id=999,
        )


def test_cluster_facility_nearest_outside_threshold(
    cluster_facility_analysis_mock,
):
    tools, _, _ = cluster_facility_analysis_mock

    result = tools.get_cluster_facility_proximity(
        cluster_id=3,
    )

    cluster = result.results[0]

    assert cluster.has_nearby_facilities is False
    assert cluster.nearby_facilities_count == 0
    assert cluster.nearby_facilities == []
    assert cluster.nearest_facility_distance_m == 1500.0


def test_cluster_facility_empty_analysis(
    cluster_facility_analysis_mock,
):
    tools, data, _ = cluster_facility_analysis_mock

    data["summary"] = {
        "total_clusters": 0,
        "total_facilities": 5,
        "clusters_with_nearby_facilities": 0,
        "distance_threshold_m": 1000.0,
    }

    data["cluster_facility_proximity"] = []

    result = tools.get_cluster_facility_proximity()

    assert result.returned_clusters == 0
    assert result.total_cluster_facility_matches == 0
    assert result.summary.clusters_without_nearby_facilities == 0
    assert result.summary.analysis_crs == "EPSG:32636"
    assert result.results == []


def test_cluster_facility_json_serialization(
    cluster_facility_analysis_mock,
):
    import json

    tools, _, _ = cluster_facility_analysis_mock

    result = tools.get_cluster_facility_proximity()
    payload = result.model_dump(mode="json")

    json.dumps(payload, allow_nan=False)

    assert "geometry" not in payload
    assert payload["algorithm"] == "DBSCAN"
    assert payload["limitations"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"distance_m": 0},
        {"distance_m": -100},
        {"distance_m": True},
        {"distance_m": float("nan")},
        {"distance_m": float("inf")},
        {"distance_m": "1000"},
        {"eps": 0},
        {"eps": -250},
        {"eps": True},
        {"eps": float("inf")},
        {"min_samples": 0},
        {"min_samples": 2.5},
        {"min_samples": True},
        {"cluster_id": -1},
        {"cluster_id": True},
        {"limit": 0},
        {"limit": 101},
        {"facility_limit": 0},
        {"facility_limit": 101},
    ],
)
def test_cluster_facility_invalid_arguments(
    cluster_facility_analysis_mock,
    kwargs,
):
    tools, _, calls = cluster_facility_analysis_mock

    with pytest.raises(ValueError):
        tools.get_cluster_facility_proximity(**kwargs)

    assert calls == []


@pytest.fixture
def locality_priority_mock(monkeypatch):
    from rubbleloop.mcp_server import analysis_tools

    def mock_analysis(repository_root, population_year):
        rows = []

        for code, name, count, score, population in [
            ("l1", "Locality A", 2, 80.0, 1000),
            ("l2", "Locality B", 1, 60.0, 2000),
            ("l3", "Locality C", 0, None, 3000),
        ]:
            rows.append({
                "locality_code": code,
                "NAMEEN": name,
                "NAMEAR": None,
                "governorate_code": "g1",
                "residential_area_count": count,
                "mean_priority_score": score,
                "max_priority_score": score,
                "highest_priority_rank": (
                    1 if code == "l1"
                    else 3 if code == "l2"
                    else None
                ),
                "mean_overlap_pct": (
                    100.00000000001 if count else None
                ),
                "population": population,
                "data_type": "pre_2023_population_projection",
            })

        return {
            "summary": {
                "total_localities": 3,
                "localities_with_residential_areas": 2,
                "total_residential_areas": 3,
                "mapped_residential_areas": 3,
                "unmapped_residential_areas": 0,
                "population_year": population_year,
                "mapping_method": "Largest Area Overlap",
            },
            "locality_priority_comparison": rows,
        }

    monkeypatch.setattr(
        analysis_tools,
        "analyze_locality_priority_comparison",
        mock_analysis,
    )

    return analysis_tools.get_locality_priority_comparison


def test_locality_priority_ranking(locality_priority_mock):
    result = locality_priority_mock()

    assert result.returned_localities == 2
    assert result.results[0].locality_code == "l1"
    assert result.results[1].locality_code == "l2"


def test_locality_priority_limit(locality_priority_mock):
    result = locality_priority_mock(limit=1)

    assert result.returned_localities == 1
    assert result.results[0].locality_code == "l1"


def test_locality_priority_include_unscored(locality_priority_mock):
    result = locality_priority_mock(include_unscored=True)

    assert result.returned_localities == 3
    assert result.results[-1].locality_code == "l3"
    assert result.results[-1].has_priority_data is False


def test_locality_priority_specific_locality(locality_priority_mock):
    result = locality_priority_mock(locality_code="l2")

    assert result.returned_localities == 1
    assert result.results[0].mean_priority_score == 60.0


def test_locality_priority_unscored_locality(locality_priority_mock):
    result = locality_priority_mock(locality_code="l3")

    row = result.results[0]

    assert row.has_priority_data is False
    assert row.mean_priority_score is None
    assert row.max_priority_score is None
    assert row.highest_priority_rank is None
    assert row.population == 3000


def test_locality_priority_population_year(locality_priority_mock):
    result = locality_priority_mock(population_year=2025)

    assert result.population_year == 2025
    assert result.summary.population_year == 2025


def test_locality_priority_weights(locality_priority_mock):
    result = locality_priority_mock()

    assert result.weights == {
        "building_damage": 40,
        "debris": 30,
        "population_exposure": 20,
        "critical_facilities_proximity": 10,
    }


def test_locality_priority_overlap_precision(locality_priority_mock):
    result = locality_priority_mock()

    assert result.results[0].mean_overlap_pct == 100.0


def test_locality_priority_strict_json(locality_priority_mock):
    import json

    result = locality_priority_mock(include_unscored=True)

    payload = result.model_dump(mode="json")

    json.dumps(payload, allow_nan=False)

    assert payload["results"][-1]["mean_priority_score"] is None


def test_locality_priority_unknown_code(locality_priority_mock):
    with pytest.raises(ValueError, match="was not found"):
        locality_priority_mock(locality_code="unknown")


@pytest.mark.parametrize(
    "arguments",
    [
        {"locality_code": ""},
        {"locality_code": "   "},
        {"locality_code": 123},
        {"population_year": 2016},
        {"population_year": 2027},
        {"population_year": True},
        {"population_year": "2026"},
        {"population_year": 2026.0},
        {"include_unscored": "true"},
        {"include_unscored": 1},
        {"include_unscored": None},
        {"limit": 0},
        {"limit": 34},
        {"limit": -1},
        {"limit": True},
        {"limit": 2.5},
        {"limit": "10"},
    ],
)
def test_locality_priority_invalid_arguments(
    locality_priority_mock,
    arguments,
):
    with pytest.raises(ValueError):
        locality_priority_mock(**arguments)


# MCP-008: exercise the public tools with the same synthetic analysis fixtures.
def test_spatial_hotspot_delivery(mock_clustering_analysis, monkeypatch):
    from rubbleloop.backend import workspace
    from rubbleloop.backend.workspace_delivery import _layer_instruction
    from rubbleloop.llm.assistant_schemas import AssistantVisualization

    refs = []
    for eps, samples in [(175.5, 2), (300, 4)]:
        result = analysis_tools.get_debris_clusters(eps, samples, limit=2)
        ref, = result.spatial_metadata.feature_refs
        assert ref.feature_ids == [str(c.cluster_id) for c in result.clusters]
        assert "-1" not in ref.feature_ids
        assert (ref.eps, ref.min_samples) == (eps, samples)
        refs.append(ref)

    view = AssistantVisualization(layers=refs)
    layers = AssistantVisualization.model_validate_json(view.model_dump_json()).layers
    assert layers == refs and layers[0] != layers[1]
    assert all(_layer_instruction(i, r).status == "ready" for i, r in enumerate(layers))

    def hotspots(eps, min_samples):
        assert (eps, min_samples) == (175.5, 2)
        return {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": None, "properties": {"cluster_id": int(key)}}
            for key in reversed(layers[0].feature_ids)
        ]}

    monkeypatch.setattr(workspace.analysis, "get_hotspots_geojson", hotspots)
    request = workspace.FeatureReferenceRequest(**layers[0].model_dump(), limit=1)
    page = workspace.get_referenced_features(request)
    assert page.matched_count == 2 and page.truncated and page.next_offset == 1
    assert page.features[0].id == layers[0].feature_ids[0]
    page = workspace.get_referenced_features(request.model_copy(update={"offset": 1}))
    assert not page.truncated and page.features[0].id == layers[0].feature_ids[1]


def test_spatial_buffer(population_near_debris_mock):
    from rubbleloop.backend.workspace_delivery import _layer_instruction

    result = analysis_tools.get_population_near_debris(132.5)
    ref, = result.spatial_metadata.feature_refs
    assert ref.feature_ids == ['["unep_debris_gaza",132.5]']
    assert ref.distance_m == 132.5
    assert _layer_instruction(0, ref).status == "ready"
    legacy = ref.model_copy(update={"distance_m": None})
    assert set(legacy.model_dump()) == {"layer_name", "id_field", "feature_ids"}
    assert _layer_instruction(0, legacy).status == "unsupported"


@pytest.mark.parametrize("tool,layer", [
    ("get_residential_exposure", "residential_areas_gaza"),
    ("get_population_exposure", "residential_population_exposure"),
    ("get_priority_ranking", "residential_priority"),
])
def test_spatial_residential_scope(mock_residential_analyses, tool, layer):
    result = getattr(analysis_tools, tool)(osm_id="101")
    ref, = result.spatial_metadata.feature_refs
    assert (ref.layer_name, ref.id_field, ref.feature_ids) == (layer, "osm_id", ["101"])


def test_spatial_area_scope(mock_area_analysis):
    result = analysis_tools.get_debris_by_area("locality", "001")
    area, = result.spatial_metadata.areas
    assert (area.area_type, area.area_code) == ("locality", "001")
    assert not result.spatial_metadata.feature_refs
    with pytest.raises(ValueError):
        analysis_tools.get_debris_by_area("locality", "missing")


def test_spatial_missing_and_zero(monkeypatch):
    monkeypatch.setattr(analysis_tools, "analyze_debris_distribution", lambda root: {
        "layer": "unep_debris_gaza", "crs": "EPSG:32636",
        "total_cells": 1, "known_cells": 0, "missing_cells": 1,
        "zero_cells": 0, "positive_cells": 0, "partially_outside_boundary_cells": 0,
        "total_known_debris_tonnes": 0, "mean_debris_tonnes": None,
        "median_debris_tonnes": None, "std_debris_tonnes": None,
        "min_debris_tonnes": None, "max_debris_tonnes": None, "percentiles": {},
    })
    metadata = analysis_tools.get_debris_statistics().spatial_metadata
    assert [m.value for m in metadata.metrics] == [0, None]
    assert not metadata.feature_refs


def test_spatial_assistant_delivery_flow(
    mock_clustering_analysis, population_near_debris_mock, mock_residential_analyses,
    monkeypatch,
):
    from unittest.mock import AsyncMock

    from fastapi.testclient import TestClient

    from rubbleloop.backend import analysis, assistant, main
    from rubbleloop.llm import assistant_service
    from rubbleloop.llm.multiple_analysis import collect_analysis_results
    from rubbleloop.llm.orchestrator import AssistantResult
    from rubbleloop.llm.provider import ToolCall, ToolResult
    from rubbleloop.llm.response_validation import ResponseValidation
    from rubbleloop.llm.safe_execution import SafeAssistantResult

    calls = (
        ToolCall("get_debris_clusters", {"eps": 175.5, "min_samples": 2}, "a"),
        ToolCall("get_debris_clusters", {"eps": 300.0, "min_samples": 4}, "b"),
        ToolCall("get_population_near_debris", {"distance_m": 132.5}, "c"),
        ToolCall("get_priority_ranking", {"osm_id": "101"}, "d"),
    )
    results = tuple(
        ToolResult(call.name, getattr(analysis_tools, call.name)(
            **call.arguments
        ).model_dump(mode="json"), call.call_id)
        for call in calls
    )
    expected = [r.result["spatial_metadata"]["feature_refs"][0] for r in results]
    assert expected[-1] == {
        "layer_name": "residential_priority", "id_field": "osm_id", "feature_ids": ["101"],
    }
    internal = AssistantResult(
        question="Compare results", answer="Synthetic results", model="mock",
        provider="mock", rounds=1, tool_calls=calls, tool_results=results,
        analyses=collect_analysis_results(calls, results),
        validation=ResponseValidation(
            is_valid=True, has_evidence=True, requires_clarification=False,
        ),
    )
    monkeypatch.setattr(assistant_service, "safe_ask", AsyncMock(
        return_value=SafeAssistantResult(success=True, result=internal)
    ))
    service = assistant_service.AssistantService(assistant=object())
    monkeypatch.setattr(assistant, "get_assistant_service", lambda: service)

    received = []

    def collection(field, ids, **parameters):
        received.append(parameters)
        return {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": None, "id": key, "properties": {field: key}}
            for key in ids
        ]}

    def hotspots(*, eps, min_samples):
        return collection("cluster_id", expected[0]["feature_ids"],
                          eps=eps, min_samples=min_samples)

    def buffer(*, distance_m):
        return collection("feature_id", ['["unep_debris_gaza",132.5]'], distance_m=distance_m)

    monkeypatch.setattr(analysis, "get_hotspots_geojson", hotspots)
    monkeypatch.setattr(analysis, "get_population_near_debris_geojson", buffer)
    monkeypatch.setattr(analysis, "get_priority_geojson", lambda: collection("osm_id", ["101"]))
    client = TestClient(main.app)
    response = client.post("/assistant/ask", json={"question": internal.question})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["visualization"]["layers"] == expected
    profiles = data["visualization"]["map_profiles"]
    assert [p["layer_index"] for p in profiles] == [0, 1, 2, 3]
    for index, item in enumerate(data["analyses"]):
        profile, = item["map_profiles"]
        assert profile == results[index].result["spatial_metadata"]["map_profiles"][0]
        assert profile["layer_index"] == 0
        assert profiles[index] == {**profile, "layer_index": index}
        assert "map_profiles" not in item["layers"][0]
    groups = data["workspace"]["groups"]
    for group, item, original in zip(groups, data["analyses"], expected, strict=True):
        assert group["analysis_id"] == item["analysis_id"]
        instruction, = group["layers"]
        assert instruction["status"] == "ready"
        ref = item["layers"][instruction["reference_index"]]
        assert ref == original
        page = client.post(instruction["endpoint"], json=ref)
        assert page.status_code == 200, page.text
        assert [f["id"] for f in page.json()["features"]] == ref["feature_ids"]
    assert received == [calls[0].arguments, calls[1].arguments, calls[2].arguments, {}]


@pytest.mark.parametrize("params", [
    {}, {"eps": 100}, {"min_samples": 3},
    {"eps": 100, "min_samples": 3, "distance_m": 50},
])
def test_spatial_incomplete_or_incompatible_parameters(params):
    from fastapi.testclient import TestClient
    from rubbleloop.backend.main import app
    from rubbleloop.backend.workspace_delivery import _layer_instruction
    from rubbleloop.mcp_server.schemas import SpatialFeatureReference

    ref = SpatialFeatureReference(
        layer_name="debris_hotspots", id_field="cluster_id", feature_ids=["0"], **params
    )
    assert _layer_instruction(0, ref).status == "unsupported"
    response = TestClient(app).post("/workspace/features", json=ref.model_dump())
    assert response.status_code == 422


@pytest.mark.parametrize("params", [
    {"eps": 0}, {"eps": float("inf")}, {"min_samples": 0}, {"min_samples": True},
    {"min_samples": 1.5}, {"distance_m": -1}, {"distance_m": "125"},
])
def test_spatial_invalid_parameter_types_and_ranges(params):
    from pydantic import ValidationError
    from rubbleloop.mcp_server.schemas import SpatialFeatureReference

    with pytest.raises(ValidationError):
        SpatialFeatureReference(
            layer_name="debris_hotspots", id_field="cluster_id", feature_ids=["0"], **params
        )


def test_building_geometry_references_follow_filtered_aggregate(mock_building_analysis, monkeypatch):
    import pandas as pd
    from rubbleloop.mcp_server import analysis_tools
    frame = pd.DataFrame({
        "Governorate": ["Gaza"] * 100 + ["Elsewhere"] * 30,
        "Municipality": ["Jabalya"] * 100 + ["Other"] * 30,
    }, index=list(range(1000, 1130)))
    monkeypatch.setattr(analysis_tools, "load_vector_layer", lambda *args, **kwargs: frame)
    output = analysis_tools.get_building_damage("municipality", area_name="Jabalya")
    ref = output.spatial_metadata.feature_refs[0]
    assert ref.layer_name == "unosat_buildings_gaza" and ref.id_field == "fid"
    assert ref.feature_ids == [str(i) for i in range(1000, 1100)]
    assert output.selected_feature_count == len(ref.feature_ids)
