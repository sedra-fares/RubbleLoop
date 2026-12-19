"""Tests for the spatial analysis API integration."""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest

from fastapi.testclient import TestClient
from rasterio.crs import CRS
from shapely.geometry import LineString, Point, Polygon, shape

from rubbleloop.backend import analysis, main


client = TestClient(main.app)


CASES = [
    (
        "debris",
        "analyze_debris_distribution",
        {"total_cells": 10},
    ),
    (
        "building-damage",
        "analyze_building_damage_distribution",
        {"total_buildings": 20},
    ),
    (
        "hotspots",
        "analyze_debris_clustering",
        {"cluster_count": 2},
    ),
    (
        "residential-exposure",
        "analyze_residential_exposure",
        {"exposure_by_residential_area": []},
    ),
    (
        "population-exposure",
        "analyze_population_exposure",
        {"total_estimated_population": 50.0},
    ),
    (
        "priority",
        "analyze_priority_scoring",
        {
            "priority_by_residential_area": [
                {"priority_rank": 1}
            ]
        },
    ),
]


@pytest.mark.parametrize(
    "path, function_name, payload",
    CASES,
)
def test_analysis_endpoint(
    monkeypatch,
    path,
    function_name,
    payload,
):
    def fake(root, **kwargs):
        assert root == main.PROJECT_ROOT

        if path == "hotspots":
            assert kwargs == {
                "eps": 250.0,
                "min_samples": 5,
            }
        else:
            assert kwargs == {}

        return payload

    monkeypatch.setattr(
        analysis,
        function_name,
        fake,
    )

    response = client.get(f"/analysis/{path}")

    assert response.status_code == 200
    assert response.json() == payload


def test_custom_hotspot_parameters(monkeypatch):
    def fake(root, **kwargs):
        return kwargs

    monkeypatch.setattr(
        analysis,
        "analyze_debris_clustering",
        fake,
    )

    response = client.get(
        "/analysis/hotspots?eps=500&min_samples=3"
    )

    assert response.status_code == 200

    assert response.json() == {
        "eps": 500.0,
        "min_samples": 3,
    }


@pytest.mark.parametrize(
    "query",
    [
        "eps=0",
        "eps=-1",
        "eps=nan",
        "eps=inf",
        "min_samples=0",
        "min_samples=1.5",
    ],
)
def test_invalid_hotspot_parameters(
    monkeypatch,
    query,
):
    def fake(*args, **kwargs):
        pytest.fail(
            "Invalid parameters reached the analysis function"
        )

    monkeypatch.setattr(
        analysis,
        "analyze_debris_clustering",
        fake,
    )

    response = client.get(
        f"/analysis/hotspots?{query}"
    )

    assert response.status_code == 422


def test_json_serialization(monkeypatch):
    payload = {
        "population_raster_crs": CRS.from_epsg(4326),
        "population_by_residential_area": [
            {
                "osm_id": np.int64(101),
                "name": pd.NA,
                "estimated_population": np.float32(12.5),
            },
            {
                "osm_id": "102",
                "name": np.nan,
                "estimated_population": 0.0,
            },
        ],
    }

    monkeypatch.setattr(
        analysis,
        "analyze_population_exposure",
        lambda root: payload,
    )

    response = client.get(
        "/analysis/population-exposure"
    )

    assert response.status_code == 200

    assert response.json() == {
        "population_raster_crs": "EPSG:4326",
        "population_by_residential_area": [
            {
                "osm_id": 101,
                "name": None,
                "estimated_population": 12.5,
            },
            {
                "osm_id": "102",
                "name": None,
                "estimated_population": 0.0,
            },
        ],
    }


@pytest.mark.parametrize(
    "path, function_name, payload",
    CASES,
)
def test_missing_dataset(
    monkeypatch,
    path,
    function_name,
    payload,
):
    def fake(*args, **kwargs):
        raise FileNotFoundError("private/data/path")

    monkeypatch.setattr(
        analysis,
        function_name,
        fake,
    )

    response = client.get(f"/analysis/{path}")

    assert response.status_code == 503

    assert response.json() == {
        "detail": "Required analysis dataset is unavailable."
    }


def test_processing_error(monkeypatch):
    def fake(root):
        raise ValueError("private processing details")

    monkeypatch.setattr(
        analysis,
        "analyze_debris_distribution",
        fake,
    )

    response = client.get("/analysis/debris")

    assert response.status_code == 500

    assert response.json() == {
        "detail": "Unable to perform spatial analysis."
    }


def test_openapi_analysis_routes():
    paths = client.get("/openapi.json").json()["paths"]

    for path, _, _ in CASES:
        assert "get" in paths[f"/analysis/{path}"]



def test_population_near_debris_geojson_endpoint(monkeypatch):
    exposure = gpd.GeoDataFrame(
        {
            "layer": ["unep_debris_gaza"],
            "distance_m": [100.0],
            "debris_cells": [12],
            "buffered_area_km2": [2.5],
            "estimated_population": [850.0],
            "valid_pixel_count": [20],
            "zero_population_pixel_count": [2],
            "nodata_pixel_count": [1],
            "all_touched_estimated_population": [920.0],
            "all_touched_valid_pixel_count": [24],
        },
        geometry=[
            Polygon([
                (500000, 3500000),
                (501000, 3500000),
                (501000, 3501000),
                (500000, 3501000),
                (500000, 3500000),
            ])
        ],
        crs="EPSG:32636",
    )

    calls = []

    def fake_analysis(root, distance_m):
        calls.append((root, distance_m))
        return exposure.copy()

    monkeypatch.setattr(
        analysis,
        "analyze_population_near_debris",
        fake_analysis,
    )

    response = client.get(
        "/analysis/population-near-debris/geojson"
    )

    assert response.status_code == 200
    assert calls == [(analysis.PROJECT_ROOT, 100.0)]

    result = response.json()

    assert result["type"] == "FeatureCollection"
    assert result["layer_name"] == "population_near_debris_exposure"
    assert result["feature_count"] == 1

    feature = result["features"][0]

    assert feature["id"] == '["unep_debris_gaza",100.0]'
    assert feature["geometry"]["type"] == "Polygon"
    assert feature["properties"]["distance_m"] == 100.0
    assert feature["properties"]["debris_cells"] == 12
    assert feature["properties"]["estimated_population"] == 850.0
    assert feature["properties"]["all_touched_estimated_population"] == 920.0


@pytest.mark.parametrize(
    "distance",
    ["0", "-10", "nan", "inf"],
)
def test_invalid_population_near_debris_distance(distance):
    response = client.get(
        f"/analysis/population-near-debris/geojson?distance_m={distance}"
    )

    assert response.status_code == 422


def test_priority_geojson_endpoint(monkeypatch):
    priority_result = {
        "priority_by_residential_area": [
            {
                "osm_id": "101",
                "priority_score": 85.5,
                "priority_rank": 1,
                "building_damage_score": 90.0,
                "debris_score": 80.0,
            }
        ]
    }

    residential = gpd.GeoDataFrame(
        {
            "osm_id": ["101"],
            "name": ["Test Area"],
        },
        geometry=[
            Polygon([
                (34.4, 31.4),
                (34.5, 31.4),
                (34.5, 31.5),
                (34.4, 31.5),
                (34.4, 31.4),
            ])
        ],
        crs="EPSG:4326",
    )

    monkeypatch.setattr(
        analysis,
        "analyze_priority_scoring",
        lambda root: priority_result,
    )

    monkeypatch.setattr(
        analysis,
        "load_vector_layer",
        lambda *args, **kwargs: residential.copy(),
    )

    response = client.get("/analysis/priority/geojson")

    assert response.status_code == 200

    result = response.json()

    assert result["type"] == "FeatureCollection"
    assert result["layer_name"] == "residential_priority"
    assert result["feature_count"] == 1

    feature = result["features"][0]

    assert feature["geometry"]["type"] == "Polygon"
    assert feature["properties"]["osm_id"] == "101"
    assert feature["properties"]["priority_score"] == 85.5
    assert feature["properties"]["priority_rank"] == 1



def test_priority_geojson_normalizes_join_ids(monkeypatch):
    priority_result = {
        "priority_by_residential_area": [
            {
                "osm_id": "101",
                "priority_score": 85.5,
                "priority_rank": 1,
            }
        ]
    }

    residential = gpd.GeoDataFrame(
        {"osm_id": [101], "name": ["Test Area"]},
        geometry=[
            Polygon([
                (34.4, 31.4),
                (34.5, 31.4),
                (34.5, 31.5),
                (34.4, 31.5),
                (34.4, 31.4),
            ])
        ],
        crs="EPSG:4326",
    )

    monkeypatch.setattr(
        analysis,
        "analyze_priority_scoring",
        lambda root: priority_result,
    )
    monkeypatch.setattr(
        analysis,
        "load_vector_layer",
        lambda *args, **kwargs: residential.copy(),
    )

    response = client.get("/analysis/priority/geojson")

    assert response.status_code == 200
    feature = response.json()["features"][0]
    assert feature["properties"]["osm_id"] == 101
    assert feature["properties"]["priority_score"] == 85.5


def test_priority_geojson_rejects_unmatched_residential_area(monkeypatch):
    priority_result = {
        "priority_by_residential_area": [
            {
                "osm_id": "101",
                "priority_score": 85.5,
                "priority_rank": 1,
            }
        ]
    }

    residential = gpd.GeoDataFrame(
        {"osm_id": ["102"], "name": ["Unmatched Area"]},
        geometry=[
            Polygon([
                (34.4, 31.4),
                (34.5, 31.4),
                (34.5, 31.5),
                (34.4, 31.5),
                (34.4, 31.4),
            ])
        ],
        crs="EPSG:4326",
    )

    monkeypatch.setattr(
        analysis,
        "analyze_priority_scoring",
        lambda root: priority_result,
    )
    monkeypatch.setattr(
        analysis,
        "load_vector_layer",
        lambda *args, **kwargs: residential.copy(),
    )

    response = client.get("/analysis/priority/geojson")

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Unable to generate priority GeoJSON."
    }


def test_buildings_geojson_endpoint(monkeypatch):
    buildings = gpd.GeoDataFrame(
        {
            "OBJECTID": [1],
            "SiteID": ["SITE-001"],
            "Main_Damage_Site_Class_13": ["Severe"],
            "Governorate": ["Gaza"],
            "Municipality": ["Gaza City"],
        },
        geometry=[
            Point(34.45, 31.5, 10),
        ],
        crs="EPSG:4326",
    )

    monkeypatch.setattr(
        analysis,
        "load_vector_layer",
        lambda *args, **kwargs: buildings.copy(),
    )

    response = client.get("/analysis/buildings/geojson")

    assert response.status_code == 200

    result = response.json()

    assert result["type"] == "FeatureCollection"
    assert result["layer_name"] == "building_damage"
    assert result["feature_count"] == 1

    feature = result["features"][0]

    assert feature["geometry"]["type"] == "Point"
    assert feature["geometry"]["coordinates"] == [34.45, 31.5]

    assert feature["properties"]["OBJECTID"] == 1
    assert feature["properties"]["SiteID"] == "SITE-001"
    assert (
        feature["properties"]["Main_Damage_Site_Class_13"]
        == "Severe"
    )


def test_hotspots_geojson_endpoint(monkeypatch):
    clustering_result = {
        "assignments": [
            {"source_id": 1, "cluster_id": 0, "debris_tonnes": 100.0},
            {"source_id": 2, "cluster_id": 0, "debris_tonnes": 200.0},
            {"source_id": 3, "cluster_id": 1, "debris_tonnes": 300.0},
            {"source_id": 4, "cluster_id": -1, "debris_tonnes": 50.0},
        ],
        "cluster_count": 2,
        "noise_cells": 1,
    }

    debris = gpd.GeoDataFrame(
        {"debris_0725": [100.0, 200.0, 300.0, 50.0]},
        geometry=[
            Polygon([
                (34.4, 31.4), (34.5, 31.4),
                (34.5, 31.5), (34.4, 31.5),
                (34.4, 31.4),
            ]),
            Polygon([
                (34.5, 31.4), (34.6, 31.4),
                (34.6, 31.5), (34.5, 31.5),
                (34.5, 31.4),
            ]),
            Polygon([
                (34.7, 31.4), (34.8, 31.4),
                (34.8, 31.5), (34.7, 31.5),
                (34.7, 31.4),
            ]),
            Polygon([
                (34.9, 31.4), (35.0, 31.4),
                (35.0, 31.5), (34.9, 31.5),
                (34.9, 31.4),
            ]),
        ],
        index=[1, 2, 3, 4],
        crs="EPSG:4326",
    )

    monkeypatch.setattr(
        analysis,
        "analyze_debris_clustering",
        lambda root, **kwargs: clustering_result,
    )

    monkeypatch.setattr(
        analysis,
        "load_vector_layer",
        lambda *args, **kwargs: debris.copy(),
    )

    response = client.get("/analysis/hotspots/geojson")

    assert response.status_code == 200

    result = response.json()

    assert result["type"] == "FeatureCollection"
    assert result["layer_name"] == "debris_hotspots"
    assert result["feature_count"] == 2
    assert result["noise_cells"] == 1

    features = result["features"]
    assert len(features) == 2

    first = next(
        feature for feature in features
        if feature["properties"]["cluster_id"] == 0
    )

    assert first["properties"]["cell_count"] == 2
    assert first["properties"]["known_debris_cells"] == 2
    assert first["properties"]["missing_debris_cells"] == 0
    assert first["properties"]["total_debris_tonnes"] == 300.0

    assert first["geometry"]["type"] in ("Polygon", "MultiPolygon")
    first_geometry = shape(first["geometry"])
    assert first_geometry.is_valid
    assert first_geometry.equals(
        debris.loc[[1, 2]].geometry.union_all()
    )

    second = next(
        feature for feature in features
        if feature["properties"]["cluster_id"] == 1
    )
    second_geometry = shape(second["geometry"])
    assert second_geometry.is_valid
    assert second_geometry.equals(
        debris.loc[[3]].geometry.union_all()
    )

    assert {
        feature["properties"]["cluster_id"]
        for feature in features
    } == {0, 1}


def test_roads_geojson_endpoint(monkeypatch):
    roads = gpd.GeoDataFrame(
        {
            "OBJECTID": [10],
            "road_length_m": [150.0],
            "road_type": ["Primary"],
            "road_damage_code": ["Damaged"],
            "nearby_building_count": [4],
        },
        geometry=[
            LineString([
                (34.4, 31.4),
                (34.5, 31.5),
            ])
        ],
        crs="EPSG:4326",
    )

    calls = []

    monkeypatch.setattr(
        analysis,
        "load_road_and_building_layers",
        lambda root: ("roads", "buildings"),
    )

    def fake_analysis(roads_arg, buildings_arg, distance_m):
        calls.append(distance_m)
        return roads.copy()

    monkeypatch.setattr(
        analysis,
        "analyze_road_proximity_damage",
        fake_analysis,
    )

    response = client.get("/analysis/roads/geojson")

    assert response.status_code == 200
    assert calls == [100.0]

    result = response.json()

    assert result["type"] == "FeatureCollection"
    assert result["layer_name"] == "road_damage_proximity"
    assert result["feature_count"] == 1
    assert result["distance_m"] == 100.0

    feature = result["features"][0]

    assert feature["geometry"]["type"] == "LineString"
    assert feature["properties"]["OBJECTID"] == 10
    assert feature["properties"]["road_length_m"] == 150.0
    assert feature["properties"]["road_type"] == "Primary"
    assert feature["properties"]["road_damage_code"] == "Damaged"
    assert feature["properties"]["nearby_building_count"] == 4


@pytest.mark.parametrize(
    "distance",
    ["0", "-10", "nan", "inf"],
)
def test_invalid_road_distance(distance):
    response = client.get(
        f"/analysis/roads/geojson?distance_m={distance}"
    )

    assert response.status_code == 422

def test_population_exposure_geojson_endpoint(monkeypatch, tmp_path):
    import json

    output_dir = tmp_path / "data" / "processed"
    output_dir.mkdir(parents=True)

    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "osm_id": "101",
                    "estimated_population": 5484.25,
                    "valid_pixel_count": 53,
                },
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [[[
                        [34.4, 31.4],
                        [34.5, 31.4],
                        [34.5, 31.5],
                        [34.4, 31.4],
                    ]]],
                },
            }
        ],
    }

    output_path = output_dir / "residential_population_exposure.geojson"
    output_path.write_text(json.dumps(geojson), encoding="utf-8")

    monkeypatch.setattr(analysis, "PROJECT_ROOT", tmp_path)

    def unexpected_analysis(*args, **kwargs):
        raise AssertionError("Population analysis must not be rerun.")

    monkeypatch.setattr(
        analysis,
        "analyze_population_exposure",
        unexpected_analysis,
    )

    response = client.get("/analysis/population-exposure/geojson")

    assert response.status_code == 200

    result = response.json()

    assert result["type"] == "FeatureCollection"
    assert result["layer_name"] == "residential_population_exposure"
    assert result["feature_count"] == 1
    assert result["truncated"] is False

    feature = result["features"][0]
    assert feature["properties"]["osm_id"] == "101"
    assert feature["properties"]["estimated_population"] == 5484.25
    assert feature["geometry"]["type"] == "MultiPolygon"
