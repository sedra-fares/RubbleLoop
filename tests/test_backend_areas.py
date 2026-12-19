
"""Tests for geographic area selection and filtering APIs."""

import geopandas as gpd
import pandas as pd
import pytest

from fastapi.testclient import TestClient
from shapely.geometry import Point, box, shape

from rubbleloop.backend import areas, main


client = TestClient(main.app)


@pytest.fixture
def area_data(monkeypatch):
    """Provide synthetic geographic data for API testing."""

    localities = gpd.GeoDataFrame(
        {
            "governorate_code": ["2455", "2455", "2460"],
            "locality_code": ["1001", "1002", "1003"],
            "NAMEAR": ["Area A", "Area B", "Area C"],
            "NAMEEN": ["Locality A", "Locality B", "Locality C"],
        },
        geometry=[
            box(34.40, 31.40, 34.41, 31.41),
            box(34.43, 31.40, 34.44, 31.41),
            box(34.50, 31.50, 34.51, 31.51),
        ],
        crs="EPSG:4326",
    )

    neighborhoods = gpd.GeoDataFrame(
        {
            "neighborhood_code": ["2001", "2002"],
            "Neighbourh": ["Neighborhood A", "Neighborhood B"],
            "Governorat": ["North Gaza", "North Gaza"],
        },
        geometry=[
            box(34.401, 31.401, 34.409, 31.409),
            box(34.431, 31.401, 34.439, 31.409),
        ],
        crs="EPSG:4326",
    )

    relationships = pd.DataFrame(
        {
            "locality_code": ["1001", "1002"],
            "neighborhood_code": ["2001", "2002"],
        }
    )

    population = pd.DataFrame(
        {
            "locality_code": ["1001", "1001", "1002"],
            "year": [2025, 2026, 2025],
            "population": [1000, 1050, 2000],
            "data_type": [
                "pre_2023_population_projection",
                "pre_2023_population_projection",
                "pre_2023_population_projection",
            ],
        }
    )

    monkeypatch.setattr(
        areas,
        "load_localities",
        lambda root: localities.copy(),
    )

    monkeypatch.setattr(
        areas,
        "load_neighborhoods",
        lambda root: neighborhoods.copy(),
    )

    monkeypatch.setattr(
        areas,
        "load_neighborhood_locality_relationships",
        lambda root: relationships.copy(),
    )

    monkeypatch.setattr(
        areas,
        "load_pcbs_population",
        lambda root: population.copy(),
    )

    features = gpd.GeoDataFrame(
        {"value": [10, 20, 30, 40]},
        geometry=[
            Point(34.405, 31.405),
            Point(34.435, 31.405),
            Point(34.420, 31.405),
            Point(34.505, 31.505),
        ],
        crs="EPSG:4326",
    ).to_crs("EPSG:32636")

    monkeypatch.setattr(
        main,
        "list_available_layers",
        lambda root: {"unep_debris_gaza": True},
    )

    monkeypatch.setattr(
        main,
        "get_vector_info",
        lambda root, name: {
            "crs": "EPSG:32636",
            "feature_count": len(features),
            "fid_column": "fid",
            "source_identifier_fields": ("fid",),
        },
    )

    def fake_load(root, layer_name, *, bbox=None):
        if bbox is None:
            return features.copy()

        return features[
            features.intersects(box(*bbox))
        ].copy()

    monkeypatch.setattr(
        main,
        "load_vector_layer",
        fake_load,
    )


def test_governorates(area_data):
    response = client.get("/areas/governorates")

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 2
    assert data[0]["governorate_code"] == "2455"
    assert data[0]["name_en"] == "North Gaza"
    assert data[0]["name_ar"] == "\u0634\u0645\u0627\u0644 \u063a\u0632\u0629"
    assert data[0]["locality_count"] == 2


def test_all_localities(area_data):
    response = client.get("/areas/localities")

    assert response.status_code == 200
    assert len(response.json()) == 3


def test_filtered_localities(area_data):
    response = client.get(
        "/areas/localities",
        params={"governorate_code": "2455"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

    assert all(
        item["governorate_code"] == "2455"
        for item in response.json()
    )


def test_unknown_governorate(area_data):
    response = client.get(
        "/areas/localities",
        params={"governorate_code": "invalid"},
    )

    assert response.status_code == 404


def test_all_neighborhoods(area_data):
    response = client.get("/areas/neighborhoods")

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_filtered_neighborhoods(area_data):
    response = client.get(
        "/areas/neighborhoods",
        params={"locality_code": "1001"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["neighborhood_code"] == "2001"


def test_unknown_locality(area_data):
    response = client.get(
        "/areas/neighborhoods",
        params={"locality_code": "invalid"},
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "area_type,area_code",
    [
        ("governorate", "2455"),
        ("locality", "1001"),
        ("neighborhood", "2001"),
    ],
)
def test_area_geometry(area_data, area_type, area_code):
    response = client.get(
        "/areas/geometry",
        params={
            "area_type": area_type,
            "area_code": area_code,
        },
    )

    assert response.status_code == 200

    data = response.json()
    geometry = shape(data["geometry"])

    assert data["type"] == "Feature"
    assert data["properties"]["area_code"] == area_code
    assert data["properties"]["area_type"] == area_type
    assert geometry.is_valid
    assert not geometry.is_empty
    assert len(data["bbox"]) == 4
    assert data["bbox"] == pytest.approx(geometry.bounds)


def test_unknown_geometry(area_data):
    response = client.get(
        "/areas/geometry",
        params={
            "area_type": "locality",
            "area_code": "invalid",
        },
    )

    assert response.status_code == 404


def test_locality_population(area_data):
    response = client.get(
        "/areas/population",
        params={"locality_code": "1001", "year": 2026},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["population"] == 1050
    assert data["year"] == 2026
    assert data["data_type"] == "pre_2023_population_projection"


def test_default_population_year(area_data):
    response = client.get(
        "/areas/population",
        params={"locality_code": "1001"},
    )

    assert response.status_code == 200
    assert response.json()["year"] == 2025
    assert response.json()["population"] == 1000


@pytest.mark.parametrize("year", [2016, 2027])
def test_invalid_population_year(area_data, year):
    response = client.get(
        "/areas/population",
        params={"locality_code": "1001", "year": year},
    )

    assert response.status_code == 422


def test_missing_population_record(area_data):
    response = client.get(
        "/areas/population",
        params={"locality_code": "1003", "year": 2025},
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "area_type,area_code,expected_values",
    [
        ("governorate", "2455", [10, 20]),
        ("locality", "1001", [10]),
        ("neighborhood", "2001", [10]),
    ],
)
def test_geographic_feature_filter(
    area_data, area_type, area_code, expected_values
):
    response = client.get(
        "/layers/unep_debris_gaza/features",
        params={
            "area_type": area_type,
            "area_code": area_code,
        },
    )

    assert response.status_code == 200

    data = response.json()

    values = [
        feature["properties"]["value"]
        for feature in data["features"]
    ]

    assert values == expected_values
    assert data["matched_count"] == len(expected_values)
    assert data["truncated"] is False


def test_area_filter_limit(area_data):
    response = client.get(
        "/layers/unep_debris_gaza/features",
        params={
            "area_type": "governorate",
            "area_code": "2455",
            "limit": 1,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["feature_count"] == 1
    assert data["matched_count"] == 2
    assert data["truncated"] is True


@pytest.mark.parametrize(
    "params",
    [
        {"area_type": "locality"},
        {"area_code": "1001"},
        {"area_type": "invalid", "area_code": "1001"},
        {
            "area_type": "locality",
            "area_code": "1001",
            "bbox": "34.40,31.40,34.41,31.41",
        },
    ],
)
def test_invalid_area_filters(area_data, params):
    response = client.get(
        "/layers/unep_debris_gaza/features",
        params=params,
    )

    assert response.status_code == 422


def test_unknown_feature_filter_area(area_data):
    response = client.get(
        "/layers/unep_debris_gaza/features",
        params={
            "area_type": "locality",
            "area_code": "invalid",
        },
    )

    assert response.status_code == 404


def test_missing_supplementary_dataset(monkeypatch):
    def missing_dataset(root):
        raise FileNotFoundError("Dataset missing")

    monkeypatch.setattr(
        areas,
        "load_localities",
        missing_dataset,
    )

    response = client.get("/areas/governorates")

    assert response.status_code == 503


def test_supplementary_processing_error(monkeypatch):
    def failed_loader(root):
        raise RuntimeError("Processing failed")

    monkeypatch.setattr(
        areas,
        "load_localities",
        failed_loader,
    )

    response = client.get("/areas/governorates")

    assert response.status_code == 500
