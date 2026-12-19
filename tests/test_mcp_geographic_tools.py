
"""Unit tests for RubbleLoop geographic tools."""

import json

import geopandas as gpd
import pandas as pd
import pytest

from shapely.geometry import box, Point, shape

from rubbleloop.data_access import geography
from rubbleloop.mcp_server import geographic_tools as tools


@pytest.fixture
def geographic_data(monkeypatch):
    localities = gpd.GeoDataFrame(
        {
            "locality_code": ["24552790", "24602825"],
            "governorate_code": ["2455", "2460"],
            "NAMEEN": ["Jabalya", "Gaza"],
            "NAMEAR": ["جباليا", "غزة"],
        },
        geometry=[
            box(34.45, 31.50, 34.50, 31.55),
            box(34.40, 31.45, 34.45, 31.50),
        ],
        crs="EPSG:4326",
    )

    neighborhoods = gpd.GeoDataFrame(
        {
            "neighborhood_code": ["2550525"],
            "Neighbourh": ["Jabalya El Balad"],
            "Governorat": ["North Gaza"],
        },
        geometry=[
            box(34.46, 31.51, 34.47, 31.52),
        ],
        crs="EPSG:4326",
    )

    monkeypatch.setattr(
        geography, "load_localities",
        lambda *args: localities.copy(),
    )

    monkeypatch.setattr(
        geography, "load_neighborhoods",
        lambda *args: neighborhoods.copy(),
    )

    monkeypatch.setattr(
        tools, "load_localities",
        lambda *args: localities.copy(),
    )

    return localities, neighborhoods


@pytest.mark.parametrize(
    "name, expected",
    [
        ("جَبَالِيَا", "جباليا"),
        ("أم النصر", "ام النصر"),
        ("JABALYA", "jabalya"),
        ("Al-Nnaser", "al nnaser"),
        ("  Gaza  ", "gaza"),
        ("غزة", "غزه"),
    ],
)
def test_normalize_location_name(name, expected):
    assert geography.normalize_location_name(name) == expected


def test_compact_location_name():
    assert (
        geography.compact_location_name("خان يونس")
        == geography.compact_location_name("خانيونس")
    )


def test_invalid_name_type():
    with pytest.raises(TypeError):
        geography.normalize_location_name(None)


def test_geographic_catalog(geographic_data):
    catalog = geography.build_geographic_catalog()

    assert len(catalog) == 5

    assert {
        row["area_type"] for row in catalog
    } == {"governorate", "locality", "neighborhood"}


@pytest.mark.parametrize(
    "name, expected_code",
    [
        ("جباليا", "24552790"),
        ("Jabalia", "24552790"),
        ("24552790", "24552790"),
        ("Gaza City", "24602825"),
        ("جباليا البلد", "2550525"),
    ],
)
def test_location_resolution(
    geographic_data, name, expected_code
):
    result = tools.resolve_location(name).model_dump(mode="json")

    assert result["status"] == "resolved"
    assert result["match_count"] == 1
    assert result["matches"][0]["area_code"] == expected_code


def test_ambiguous_location(geographic_data):
    result = tools.resolve_location("غزة").model_dump(mode="json")

    assert result["status"] == "ambiguous"
    assert result["match_count"] == 2


def test_location_type_filter(geographic_data):
    result = tools.resolve_location(
        "غزة", area_type="locality"
    ).model_dump(mode="json")

    assert result["status"] == "resolved"
    assert result["matches"][0]["area_code"] == "24602825"


def test_unknown_location(geographic_data):
    result = tools.resolve_location("London").model_dump(mode="json")

    assert result["status"] == "not_found"
    assert result["matches"] == []


def test_empty_location(geographic_data):
    with pytest.raises(ValueError):
        tools.resolve_location("   ")


def test_invalid_area_type(geographic_data):
    with pytest.raises(ValueError):
        tools.resolve_location("Gaza", area_type="country")


def test_locality_population(geographic_data, monkeypatch):
    population = pd.DataFrame({
        "locality_code": ["24552790"],
        "year": [2025],
        "population": [221288],
        "data_type": ["pre_2023_population_projection"],
    })

    monkeypatch.setattr(
        tools, "load_pcbs_population",
        lambda *args, **kwargs: population.copy(),
    )

    result = tools.get_locality_population(
        "24552790", 2025
    ).model_dump(mode="json")

    assert result["population"] == 221288
    assert result["year"] == 2025
    assert result["source"] == "PCBS"
    assert result["limitations"]

    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("year", [2016, 2027, True, 2025.5])
def test_invalid_population_year(year):
    with pytest.raises(ValueError):
        tools.get_locality_population("24552790", year)


def test_unknown_population_locality(geographic_data):
    with pytest.raises(ValueError):
        tools.get_locality_population("unknown", 2025)


@pytest.fixture
def relationship_data(geographic_data, monkeypatch):
    relationships = pd.DataFrame({
        "neighborhood_code": ["2550525", "2550525"],
        "locality_code": ["24552790", "24602825"],
        "intersection_m2": [950.0, 50.0],
        "neighborhood_area_m2": [1000.0, 1000.0],
        "neighborhood_share_pct": [95.0, 5.0],
        "is_dominant": [True, False],
    })

    monkeypatch.setattr(
        tools,
        "load_neighborhood_locality_relationships",
        lambda *args: relationships.copy(),
    )


def test_locality_relationships(relationship_data):
    result = tools.get_area_relationships(
        "locality", "24552790"
    ).model_dump(mode="json")

    assert result["total_relationships"] == 1
    assert result["dominant_relationships"] == 1
    assert result["results"][0]["neighborhood_share_pct"] == 95


def test_neighborhood_relationships(relationship_data):
    result = tools.get_area_relationships(
        "neighborhood", "2550525"
    ).model_dump(mode="json")

    assert result["total_relationships"] == 2
    assert result["dominant_relationships"] == 1
    assert result["results"][0]["is_dominant"] is True
    assert result["results"][1]["is_dominant"] is False

    json.dumps(result, allow_nan=False)


def test_unknown_relationship_area(relationship_data):
    with pytest.raises(ValueError):
        tools.get_area_relationships(
            "locality", "unknown"
        )


@pytest.mark.parametrize(
    "area_type, area_code",
    [
        ("governorate", "2455"),
        ("locality", "24552790"),
        ("neighborhood", "2550525"),
    ],
)
def test_area_geometry(
    geographic_data, area_type, area_code
):
    result = tools.get_area_geometry(
        area_type, area_code
    ).model_dump(mode="json")

    assert result["type"] == "Feature"
    assert result["properties"]["area_code"] == area_code
    assert len(result["bbox"]) == 4
    assert shape(result["geometry"]).is_valid

    json.dumps(result, allow_nan=False)


def test_unknown_geometry(geographic_data):
    with pytest.raises(ValueError):
        tools.get_area_geometry("locality", "unknown")


def test_feature_filtering(geographic_data, monkeypatch):
    features = gpd.GeoDataFrame(
        {"osm_id": ["1", "2", "3"]},
        geometry=[
            Point(34.46, 31.51),
            Point(34.47, 31.52),
            Point(35.00, 32.00),
        ],
        crs="EPSG:4326",
    )

    monkeypatch.setattr(
        tools, "get_vector_info",
        lambda *args: {
            "crs": "EPSG:4326",
            "feature_count": 3,
        },
    )

    monkeypatch.setattr(
        tools, "load_vector_layer",
        lambda *args, **kwargs: features.copy(),
    )

    result = tools.get_features_by_area(
        "osm_buildings_gaza",
        "locality",
        "24552790",
        limit=1,
    ).model_dump(mode="json")

    assert result["total_layer_features"] == 3
    assert result["matched_features"] == 2
    assert result["returned_features"] == 1
    assert result["truncated"] is True
    assert result["results"][0]["attributes"]["osm_id"] == "1"

    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("limit", [0, -1, 101, True, 1.5])
def test_invalid_feature_limit(limit):
    with pytest.raises(ValueError):
        tools.get_features_by_area(
            "osm_buildings_gaza",
            "locality",
            "24552790",
            limit=limit,
        )


@pytest.mark.parametrize("ids,expected", [
    ([83, 14], ["14"]), ([], []), (["nan"], []), ([""], []),
])
def test_spatial_facility_native_ids(geographic_data, monkeypatch, ids, expected):
    features = gpd.GeoDataFrame(
        {"source_layer": ["clinic"] * len(ids), "source_fid": [901] * len(ids)},
        geometry=[Point(34.46, 31.51)] * len(ids), index=ids, crs="EPSG:4326",
    )
    monkeypatch.setattr(tools, "get_vector_info", lambda *args: {
        "crs": "EPSG:4326", "feature_count": len(ids),
    })
    monkeypatch.setattr(tools, "load_vector_layer", lambda *args, **kwargs: features)
    result = tools.get_features_by_area(
        "critical_facility_points_gaza", "locality", "24552790", limit=1,
    )
    metadata = result.spatial_metadata
    assert metadata.areas[0].area_code == "24552790"
    if expected:
        ref, = metadata.feature_refs
        assert ref.id_field == "fid" and ref.feature_ids == expected
        assert result.matched_features == 2 and result.truncated
        assert result.results[0].attributes["source_fid"] == 901
    else:
        assert not metadata.feature_refs
