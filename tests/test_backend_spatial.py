"""Tests for the RubbleLoop spatial data APIs."""

import geopandas as gpd
import pytest

from fastapi.testclient import TestClient
from rasterio.crs import CRS
from rasterio.transform import from_origin
from shapely.geometry import Point, box

from rubbleloop.backend import main


client = TestClient(main.app)

LAYER = "unep_debris_gaza"

METADATA_URL = f"/layers/{LAYER}/metadata"
FEATURES_URL = f"/layers/{LAYER}/features"


@pytest.fixture
def spatial_data(monkeypatch):
    """Provide synthetic spatial data without restricted datasets."""

    gdf = gpd.GeoDataFrame(
        {"debris_0725": [100.0, None, 0.0]},
        geometry=[
            Point(12.40, 45.48, 10),
            Point(12.42, 45.50, 20),
            Point(12.44, 45.52, 30),
        ],
        crs="EPSG:4326",
    ).to_crs("EPSG:32633")

    metadata = {
        "crs": "EPSG:32633",
        "geometry_type": "Point Z",
        "feature_count": len(gdf),
        "fields": ["debris_0725"],
        "field_types": {"debris_0725": "OFTReal"},
        "field_subtypes": {"debris_0725": "OFSTNone"},
        "fid_column": "fid",
        "geometry_column": "geom",
        "source_identifier_fields": ["fid"],
        "extent": gdf.total_bounds.tolist(),
    }

    def fake_load(root, layer_name, *, bbox=None):
        assert root == main.PROJECT_ROOT
        assert layer_name == LAYER

        if bbox is None:
            return gdf.copy()

        return gdf[gdf.intersects(box(*bbox))].copy()

    monkeypatch.setattr(
        main,
        "list_available_layers",
        lambda root: {LAYER: True},
    )

    monkeypatch.setattr(
        main,
        "get_vector_info",
        lambda root, name: metadata,
    )

    monkeypatch.setattr(
        main,
        "load_vector_layer",
        fake_load,
    )

    return metadata


def test_layer_metadata(spatial_data):
    response = client.get(METADATA_URL)

    assert response.status_code == 200

    data = response.json()

    assert data["layer_name"] == LAYER
    assert data["crs"] == "EPSG:32633"
    assert data["feature_count"] == 3
    assert data["fields"] == ["debris_0725"]


@pytest.mark.parametrize("endpoint", ["metadata", "features"])
def test_unknown_layer(spatial_data, endpoint):
    response = client.get(f"/layers/invalid_layer/{endpoint}")

    assert response.status_code == 404


@pytest.mark.parametrize("endpoint", ["metadata", "features"])
def test_unavailable_layer(monkeypatch, endpoint):
    monkeypatch.setattr(
        main,
        "list_available_layers",
        lambda root: {LAYER: False},
    )

    response = client.get(f"/layers/{LAYER}/{endpoint}")

    assert response.status_code == 503


def test_geojson_features(spatial_data):
    response = client.get(
        FEATURES_URL,
        params={"limit": 2},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["type"] == "FeatureCollection"
    assert data["feature_count"] == 2
    assert data["matched_count"] == 3
    assert data["truncated"] is True

    assert len(data["features"]) == 2

    first = data["features"][0]

    assert first["geometry"]["type"] == "Point"

    # Coordinates must be longitude and latitude in 2D.
    assert first["geometry"]["coordinates"] == pytest.approx(
        [12.40, 45.48]
    )

    assert first["properties"]["debris_0725"] == 100.0


def test_missing_and_zero_values(spatial_data):
    response = client.get(
        FEATURES_URL,
        params={"limit": 3},
    )

    assert response.status_code == 200

    data = response.json()

    values = [
        feature["properties"]["debris_0725"]
        for feature in data["features"]
    ]

    assert values == [100.0, None, 0.0]
    assert data["truncated"] is False


def test_bounding_box(spatial_data):
    response = client.get(
        FEATURES_URL,
        params={
            "limit": 10,
            "bbox": "12.39,45.47,12.41,45.49",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["feature_count"] == 1
    assert data["matched_count"] == 1
    assert data["truncated"] is False


def test_empty_spatial_result(spatial_data):
    response = client.get(
        FEATURES_URL,
        params={"bbox": "12.50,45.60,12.51,45.61"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["features"] == []
    assert data["feature_count"] == 0
    assert data["matched_count"] == 0
    assert data["truncated"] is False


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 5001},
        {"bbox": "12.41,45.49,12.39,45.47"},
        {"bbox": "invalid"},
        {"bbox": "nan,45.47,12.41,45.49"},
    ],
)
def test_invalid_parameters(spatial_data, params):
    response = client.get(
        FEATURES_URL,
        params=params,
    )

    assert response.status_code == 422


def test_large_layer_requires_bbox(spatial_data):
    spatial_data["feature_count"] = 50000

    response = client.get(FEATURES_URL)

    assert response.status_code == 422
    assert "bounding box" in response.json()["detail"]


def test_population_metadata(monkeypatch):
    metadata = {
        "crs": CRS.from_epsg(4326),
        "width": 420,
        "height": 450,
        "bounds": (12.0, 45.0, 12.42, 45.45),
        "transform": from_origin(
            12.0, 45.45, 0.001, 0.001
        ),
        "nodata": -99999.0,
        "dtype": "float32",
    }

    monkeypatch.setattr(
        main,
        "get_population_info",
        lambda root: metadata,
    )

    response = client.get("/population/metadata")

    assert response.status_code == 200

    data = response.json()

    assert data["crs"] == "EPSG:4326"
    assert data["width"] == 420
    assert data["height"] == 450
    assert data["nodata"] == -99999.0
    assert data["dtype"] == "float32"
    assert len(data["bounds"]) == 4
    assert len(data["transform"]) == 6


def test_missing_population_dataset(monkeypatch):
    def missing_dataset(root):
        raise FileNotFoundError("Dataset missing")

    monkeypatch.setattr(
        main,
        "get_population_info",
        missing_dataset,
    )

    response = client.get("/population/metadata")

    assert response.status_code == 503


def test_missing_vector_dataset(spatial_data, monkeypatch):
    def missing_dataset(*args, **kwargs):
        raise FileNotFoundError("Dataset missing")

    monkeypatch.setattr(
        main,
        "load_vector_layer",
        missing_dataset,
    )

    response = client.get(FEATURES_URL)

    assert response.status_code == 503


def test_geojson_timestamp_serialization():
    import json

    import geopandas as gpd
    import pandas as pd
    from shapely.geometry import Point

    from rubbleloop.backend.main import (
        _serialize_spatial_attribute,
    )

    gdf = gpd.GeoDataFrame(
        {
            "created_date": [
                pd.Timestamp("2025-07-01"),
                pd.NaT,
            ],
            "value": [10, 20],
        },
        geometry=[
            Point(34.4, 31.5),
            Point(34.5, 31.6),
        ],
        crs="EPSG:4326",
    )

    result = json.loads(
        gdf.to_json(
            na="null",
            drop_id=False,
            default=_serialize_spatial_attribute,
        )
    )

    features = result["features"]

    assert features[0]["properties"]["created_date"] == (
        "2025-07-01T00:00:00"
    )

    assert features[1]["properties"]["created_date"] is None
    assert features[0]["properties"]["value"] == 10
    assert features[1]["properties"]["value"] == 20


def test_serializer_uses_stable_index_ids_and_preserves_2d_geometry():
    from rubbleloop.backend.serialization import serialize_feature_collection

    gdf = gpd.GeoDataFrame(
        {"value": [10, 20]},
        geometry=[
            Point(34.4, 31.5, 100),
            Point(34.5, 31.6, 200),
        ],
        index=[101, 205],
        crs="EPSG:4326",
    )

    result = serialize_feature_collection(
        gdf,
        layer_name="test_layer",
        id_fields=("fid",),
        index_field="fid",
    )

    assert [feature["id"] for feature in result["features"]] == [101, 205]
    assert result["feature_count"] == 2
    assert result["features"][0]["geometry"]["coordinates"] == [34.4, 31.5]
    assert len(result["features"][1]["geometry"]["coordinates"]) == 2


def test_serializer_uses_composite_ids_and_preserves_properties():
    from rubbleloop.backend.serialization import serialize_feature_collection

    gdf = gpd.GeoDataFrame(
        {
            "source_layer": ["gis_osm_pois_free"],
            "source_fid": [7295],
            "osm_id": ["503992975"],
        },
        geometry=[Point(34.4, 31.5)],
        crs="EPSG:4326",
    )

    result = serialize_feature_collection(
        gdf,
        layer_name="critical_facility_points_gaza",
        id_fields=("source_layer", "source_fid"),
    )

    feature = result["features"][0]
    assert feature["id"] == '["gis_osm_pois_free",7295]'
    assert feature["properties"]["osm_id"] == "503992975"


def test_serializer_reprojects_geometry_to_epsg_4326():
    from pyproj import Transformer

    from rubbleloop.backend.serialization import serialize_feature_collection

    transformer = Transformer.from_crs(
        "EPSG:4326", "EPSG:3857", always_xy=True
    )
    x, y = transformer.transform(34.4, 31.5)

    gdf = gpd.GeoDataFrame(
        {"fid": [1]},
        geometry=[Point(x, y)],
        crs="EPSG:3857",
    )

    result = serialize_feature_collection(
        gdf,
        layer_name="projected_layer",
        id_fields=("fid",),
    )

    coordinates = result["features"][0]["geometry"]["coordinates"]
    assert coordinates[0] == pytest.approx(34.4, abs=1e-5)
    assert coordinates[1] == pytest.approx(31.5, abs=1e-5)


def test_serializer_rejects_null_identifiers():
    from rubbleloop.backend.serialization import serialize_feature_collection

    gdf = gpd.GeoDataFrame(
        {"fid": [1, None]},
        geometry=[Point(34.4, 31.5), Point(34.5, 31.6)],
        crs="EPSG:4326",
    )

    with pytest.raises(ValueError, match="Null feature identifier"):
        serialize_feature_collection(
            gdf,
            layer_name="test_layer",
            id_fields=("fid",),
        )


def test_serializer_rejects_duplicate_identifiers():
    from rubbleloop.backend.serialization import serialize_feature_collection

    gdf = gpd.GeoDataFrame(
        {"fid": [7, 7]},
        geometry=[Point(34.4, 31.5), Point(34.5, 31.6)],
        crs="EPSG:4326",
    )

    with pytest.raises(ValueError, match="Duplicate feature identifiers"):
        serialize_feature_collection(
            gdf,
            layer_name="test_layer",
            id_fields=("fid",),
        )


def test_serializer_rejects_missing_identifier_field():
    from rubbleloop.backend.serialization import serialize_feature_collection

    gdf = gpd.GeoDataFrame(
        {"other": [1]},
        geometry=[Point(34.4, 31.5)],
        crs="EPSG:4326",
    )

    with pytest.raises(ValueError, match="unavailable"):
        serialize_feature_collection(
            gdf,
            layer_name="test_layer",
            id_fields=("missing_id",),
        )


@pytest.mark.parametrize(
    ("layer_name", "geometry", "expected_type"),
    [
        (
            "critical_facility_points_gaza",
            Point(34.4, 31.5),
            "Point",
        ),
        (
            "critical_facility_polygons_gaza",
            box(34.4, 31.5, 34.5, 31.6),
            "Polygon",
        ),
    ],
)
def test_critical_facility_geojson_features(
    monkeypatch,
    layer_name,
    geometry,
    expected_type,
):
    gdf = gpd.GeoDataFrame(
        {
            "source_layer": ["gis_osm_pois_free"],
            "source_fid": [7295],
            "osm_id": ["503992975"],
            "name": ["Test facility"],
        },
        geometry=[geometry],
        crs="EPSG:4326",
    )

    metadata = {
        "crs": "EPSG:4326",
        "geometry_type": expected_type,
        "feature_count": 1,
        "fields": ["source_layer", "source_fid", "osm_id", "name"],
        "field_types": {},
        "field_subtypes": {},
        "fid_column": "fid",
        "geometry_column": "geom",
        "source_identifier_fields": ["source_layer", "source_fid"],
        "extent": gdf.total_bounds.tolist(),
    }

    monkeypatch.setattr(
        main,
        "list_available_layers",
        lambda root: {layer_name: True},
    )
    monkeypatch.setattr(
        main,
        "get_vector_info",
        lambda root, name: metadata,
    )
    monkeypatch.setattr(
        main,
        "load_vector_layer",
        lambda root, name, *, bbox=None: gdf.copy(),
    )

    response = client.get(f"/layers/{layer_name}/features")

    assert response.status_code == 200

    feature = response.json()["features"][0]

    assert feature["geometry"]["type"] == expected_type
    assert feature["id"] == '["gis_osm_pois_free",7295]'
    assert feature["properties"]["osm_id"] == "503992975"
    assert feature["properties"]["name"] == "Test facility"

def test_feature_pagination(spatial_data):
    first = client.get(FEATURES_URL, params={"limit": 2}).json()
    second = client.get(FEATURES_URL, params={"limit": 2, "offset": 2}).json()
    end = client.get(FEATURES_URL, params={"limit": 2, "offset": 3}).json()
    assert [f["id"] for f in first["features"] + second["features"]] == [0, 1, 2]
    assert first["truncated"] is True
    assert second["matched_count"] == 3
    assert second["feature_count"] == 1
    assert second["truncated"] is False
    assert end["features"] == []
    assert end["truncated"] is False


def test_negative_offset(spatial_data):
    assert client.get(FEATURES_URL, params={"offset": -1}).status_code == 422
