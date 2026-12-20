"""Phase 5 API tests with synthetic data; no Gemini calls or private datasets."""

from pathlib import Path
import json

import geopandas as gpd
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from shapely.geometry import Point

from rubbleloop.backend import assistant, main, workspace, workspace_overview, analysis
from rubbleloop.backend.workspace_schemas import GeographicBounds, Geometry
from rubbleloop.llm.assistant_schemas import (
    AssistantAnalysis, AssistantAnalysisCoverage, AssistantErrorResponse,
    AssistantResponse, AssistantValidationResponse, AssistantVisualization,
)
from rubbleloop.mcp_server.schemas import (
    SpatialAreaReference, SpatialFeatureReference, SpatialMetric,
)

client = TestClient(main.app)
LAYER = "unep_debris_gaza"


@pytest.fixture
def vector(monkeypatch):
    frame = gpd.GeoDataFrame(
        {"debris_0725": [10.0, None, 0.0]},
        geometry=[Point(34.1, 31.2), Point(34.2, 31.3), Point(34.3, 31.4)],
        index=[11, 21, 31],
        crs="EPSG:4326",
    )
    reads = []
    monkeypatch.setattr(workspace, "list_available_layers", lambda _: {LAYER: True})
    monkeypatch.setattr(workspace, "get_vector_info", lambda *_: {
        "source_identifier_fields": ["fid"], "fid_column": "fid", "crs": "EPSG:4326",
    })

    def load(root, layer, *, columns=None, read_geometry=True, fids=None):
        reads.append((columns, read_geometry, fids))
        if not read_geometry:
            return pd.DataFrame(frame.drop(columns="geometry"))[columns].copy()
        assert fids is not None, "Only the requested geometry page may be loaded."
        # Simulate a driver returning its own ordering.
        return frame.loc[sorted(fids)].copy()

    monkeypatch.setattr(workspace, "load_vector_layer", load)
    return frame, reads


def feature_request(**overrides):
    return {
        "layer_name": LAYER, "id_field": "source_fid",
        "feature_ids": ["31", "11", "99", "21"], **overrides,
    }


def test_exact_reference_pagination_and_missing_ids(vector):
    _, reads = vector
    first = client.post("/workspace/features", json=feature_request(limit=2))
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["feature_count"] == 2
    assert body["matched_count"] == 3
    assert body["truncated"] and body["next_offset"] == 2
    assert body["missing_feature_ids"] == ["99"]
    assert [f["id"] for f in body["features"]] == [31, 11]
    assert body["features"][0]["properties"]["debris_0725"] == 0
    assert body["features"][0]["geometry"] == {
        "type": "Point", "coordinates": [34.3, 31.4],
    }
    assert body["bounds"] == {"west": 34.1, "south": 31.2, "east": 34.3, "north": 31.4}
    assert body["source_ids"] == ["unep"]
    assert reads == [([], False, None), (None, True, [31, 11])]

    second = client.post("/workspace/features", json=feature_request(limit=2, offset=2))
    assert second.status_code == 200, second.text
    data = second.json()
    assert data["features"][0]["id"] == 21
    assert data["features"][0]["properties"]["debris_0725"] is None
    assert data["next_offset"] is None and not data["truncated"]


def test_empty_and_offset_past_end_do_not_load_geometry(vector):
    _, reads = vector
    for payload, count in [
        (feature_request(feature_ids=["999"]), 0),
        (feature_request(offset=4), 3),
    ]:
        response = client.post("/workspace/features", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["features"] == []
        assert data["matched_count"] == count
        assert data["bounds"] is None
        assert data["next_offset"] is None
    assert all(not read_geometry for _, read_geometry, _ in reads)


@pytest.mark.parametrize("overrides,code", [
    ({"layer_name": "arbitrary"}, 404),
    ({"id_field": "not_registered"}, 422),
    ({"feature_ids": ["11", "11"]}, 422),
    ({"feature_ids": ["   "]}, 422),
    ({"feature_ids": [" 11"]}, 422),
    ({"feature_ids": [11]}, 422),
    ({"feature_ids": []}, 422),
    ({"limit": 501}, 422),
    ({"offset": -1}, 422),
    ({"eps": 250}, 422),
])
def test_invalid_ref_requests(vector, overrides, code):
    assert client.post("/workspace/features", json=feature_request(**overrides)).status_code == code


def test_missing_dataset(monkeypatch):
    monkeypatch.setattr(workspace, "list_available_layers", lambda _: {LAYER: False})
    assert client.post("/workspace/features", json=feature_request()).status_code == 503


def test_ambiguous_source_identifier(vector, monkeypatch):
    frame, _ = vector
    frame.index = [11, 11, 31]
    assert client.post("/workspace/features", json=feature_request()).status_code == 500


def test_composite_feature_id_and_exact_id_lookup(monkeypatch):
    layer = "critical_facility_points_gaza"
    frame = gpd.GeoDataFrame(
        {"source_layer": ["poi", "other"], "source_fid": [3, 3], "osm_id": ["7", "7"]},
        geometry=[Point(34, 31), Point(34.1, 31)], index=[4, 5], crs="EPSG:4326"
    )
    monkeypatch.setattr(workspace, "list_available_layers", lambda _: {layer: True})
    monkeypatch.setattr(workspace, "get_vector_info", lambda *_: {
        "source_identifier_fields": ["source_layer", "source_fid"], "fid_column": "fid", "crs": "EPSG:4326",
    })

    def load(*_, columns=None, read_geometry=True, fids=None):
        if not read_geometry:
            return pd.DataFrame(frame.drop(columns="geometry"))[columns]
        return frame.loc[fids]

    monkeypatch.setattr(workspace, "load_vector_layer", load)
    response = client.post("/workspace/features", json=feature_request(
        layer_name=layer, id_field="feature_id", feature_ids=['["other",3]']
    ))
    assert response.status_code == 200, response.text
    assert response.json()["features"][0]["id"] == '["other",3]'
    assert client.post("/workspace/features", json=feature_request(
        layer_name=layer, id_field="source_fid", feature_ids=["3"]
    )).status_code == 422


def test_derived_parameters_and_stable_cluster_id(monkeypatch):
    calls = []

    def hotspots(*, eps, min_samples):
        calls.append((eps, min_samples))
        return {"type": "FeatureCollection", "features": [{
            "type": "Feature", "id": "temporary_row_0",
            "geometry": {"type": "Point", "coordinates": [34.2, 31.2]},
            "properties": {"cluster_id": 12, "cell_count": 7},
        }]}

    monkeypatch.setattr(analysis, "get_hotspots_geojson", hotspots)
    body = feature_request(layer_name="debris_hotspots", id_field="cluster_id", feature_ids=["12"])
    assert client.post("/workspace/features", json=body).status_code == 422
    assert calls == []
    result = client.post("/workspace/features", json={**body, "eps": 375, "min_samples": 4})
    assert result.status_code == 200, result.text
    assert calls == [(375.0, 4)]
    assert result.json()["features"][0]["id"] == "12"


def test_no_matching_derived_geometry(monkeypatch):
    monkeypatch.setattr(analysis, "get_hotspots_geojson", lambda **_: {
        "type": "FeatureCollection", "features": []
    })
    response = client.post("/workspace/features", json=feature_request(
        layer_name="debris_hotspots", id_field="cluster_id", feature_ids=["2"],
        eps=250, min_samples=5,
    ))
    assert response.status_code == 200
    assert response.json()["missing_feature_ids"] == ["2"]


def test_road_damage_reference_uses_parameterized_geometry(monkeypatch):
    calls = []

    def roads(*, distance_m):
        calls.append(distance_m)
        return {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": 4,
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[34.0, 31.0], [34.1, 31.1]],
                    },
                    "properties": {
                        "OBJECTID": 4,
                        "road_length_m": 200.0,
                        "nearby_building_count": 3,
                    },
                },
                {
                    "type": "Feature",
                    "id": 5,
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[34.1, 31.1], [34.2, 31.2]],
                    },
                    "properties": {
                        "OBJECTID": 5,
                        "road_length_m": 150.0,
                        "nearby_building_count": 1,
                    },
                },
            ],
        }

    monkeypatch.setattr(analysis, "get_roads_geojson", roads)
    response = client.post("/workspace/features", json={
        "layer_name": "road_damage_proximity",
        "id_field": "OBJECTID",
        "feature_ids": ["5"],
        "distance_m": 175,
        "limit": 1,
    })

    assert response.status_code == 200, response.text
    assert calls == [175.0]
    feature, = response.json()["features"]
    assert feature["id"] == "5"
    assert feature["properties"]["nearby_building_count"] == 1


def test_geojson_schema_rejects_bad_bounds_and_coordinates():
    with pytest.raises(ValidationError):
        GeographicBounds(west=35, east=34, south=31, north=31)
    with pytest.raises(ValidationError):
        Geometry(type="Point", coordinates=[float("nan"), 31])
    with pytest.raises(ValidationError):
        Geometry(type="Point", coordinates=[350, 31])
    with pytest.raises(ValidationError):
        Geometry(type="LineString", coordinates=[34, 31])


def assistant_result(**overrides):
    return AssistantResponse(
        **{
            "success": True, "session_id": "mock-session", "answer": "Synthetic result.",
            "model": "mock-model", "provider": "mock", "rounds": 1,
            "tools_used": ["get_debris_by_area"],
            "validation": AssistantValidationResponse(
                is_valid=True, has_evidence=True, requires_clarification=False
            ),
            **overrides,
        }
    )


def fake_assistant(monkeypatch, result):
    class Service:
        async def ask(self, request):
            return result
    monkeypatch.setattr(assistant, "get_assistant_service", Service)


def _reference(layer=LAYER, field="fid"):
    return SpatialFeatureReference(layer_name=layer, id_field=field, feature_ids=["11"])


def test_assistant_structured_metadata_and_delivery(monkeypatch, vector):
    result = assistant_result(visualization=AssistantVisualization(
        areas=[SpatialAreaReference(area_type="locality", area_code="MOCK_001", name="Mock locality")],
        layers=[_reference()],
        metrics=[SpatialMetric(label="Mock debris", value=10, unit="metric tonnes")],
    ))
    fake_assistant(monkeypatch, result)
    response = client.post("/assistant/ask", json={"question": "كم ركام؟"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["visualization"]["metrics"][0]["value"] == 10
    group = data["workspace"]["groups"][0]
    assert group["analysis_id"] is None
    assert group["areas"][0]["endpoint"] == "/areas/geometry"
    assert group["layers"][0]["endpoint"] == "/workspace/features"
    assert group["map_action"] == "focus_results"
    assert {"pcbs_localities", "unep"} <= set(group["source_ids"])
    assert vector[1] == [], "Chat responses must not load any geometries."
    # Follow the returned contract exactly.
    ref = data["visualization"]["layers"][group["layers"][0]["reference_index"]]
    geo = client.post(group["layers"][0]["endpoint"], json=ref)
    assert geo.status_code == 200
    assert geo.json()["features"][0]["id"] == 11


def test_partial_multiple_analyses_not_merged(monkeypatch):
    first = AssistantAnalysis(
        analysis_id="1", tool_name="get_debris_by_area", status="available",
        layers=[_reference()],
    )
    second = AssistantAnalysis(
        analysis_id="2", tool_name="get_debris_clusters", status="available",
        layers=[_reference("debris_hotspots", "cluster_id")],
    )
    unavailable = AssistantAnalysis(
        analysis_id="3", tool_name="get_road_damage", status="unavailable",
    )
    result = assistant_result(
        visualization=AssistantVisualization(layers=[_reference()]),
        analyses=[first, second, unavailable],
        analysis_coverage=AssistantAnalysisCoverage(
            status="partial", covered_requirements=["debris"], missing_requirements=["roads"]
        ),
    )
    fake_assistant(monkeypatch, result)
    data = client.post("/assistant/ask", json={"question": "Compare data"}).json()
    groups = data["workspace"]["groups"]
    assert [g["analysis_id"] for g in groups] == ["1", "2"]
    assert groups[1]["layers"][0]["status"] == "unsupported"
    assert groups[1]["layers"][0]["endpoint"] is None
    assert data["analysis_coverage"]["status"] == "partial"
    assert data["analyses"][2]["status"] == "unavailable"


@pytest.mark.parametrize("clarification,evidence", [(True, False), (False, False), (False, True)])
def test_no_visualization_not_invented(monkeypatch, clarification, evidence):
    fake_assistant(monkeypatch, assistant_result(
        validation=AssistantValidationResponse(
            is_valid=True, has_evidence=evidence, requires_clarification=clarification
        )
    ))
    response = client.post("/assistant/ask", json={"question": "Hello"})
    assert response.status_code == 200
    assert response.json()["workspace"] is None


def test_assistant_error_preserved(monkeypatch):
    fake_assistant(monkeypatch, AssistantResponse(
        success=False, error=AssistantErrorResponse(
            code="rate_limit", message="Synthetic quota", retryable=True
        )
    ))
    response = client.post("/assistant/ask", json={"question": "Hello"})
    assert response.status_code == 429
    assert response.json()["workspace"] is None


def test_overview_reads_actual_results_and_reports_missing(monkeypatch):
    calls = []

    def debris():
        calls.append("debris")
        return {"total_cells": 3, "known_cells": 2, "missing_cells": 1, "total_known_debris_tonnes": 10}

    def missing():
        raise FileNotFoundError()

    monkeypatch.setattr(analysis, "get_debris_statistics", debris)
    monkeypatch.setattr(analysis, "get_building_damage_statistics", missing)
    monkeypatch.setattr(analysis, "get_population_exposure", lambda: {
        "total_residential_zones": 2, "total_estimated_population": 11.3
    })
    monkeypatch.setattr(workspace_overview, "get_vector_info", lambda *_: {"feature_count": 4})
    response = client.get("/workspace/overview")
    assert response.status_code == 200, response.text
    sections = {row["key"]: row for row in response.json()["sections"]}
    assert calls == ["debris"]
    assert sections["debris"]["metrics"][-1]["value"] == 10
    assert sections["building_damage"]["status"] == "unavailable"
    assert sections["building_damage"]["metrics"] == []
    assert sections["population_exposure"]["metrics"][-1]["value"] == 11.3
    sources = {item["id"]: item for item in client.get("/workspace/sources").json()}
    assert sources["unep"]["assessment_date"] == "2025-07"
    for section in sections.values():
        assert set(section["source_ids"]) <= sources.keys()


def test_openapi_contracts():
    paths = client.get("/openapi.json").json()["paths"]
    assert "/workspace/features" in paths
    assert "/workspace/overview" in paths
    assert "/workspace/sources" in paths
    assert "/assistant/ask" in paths
    assert "/areas/geometry" in paths


def test_fixture_schema():
    path = Path(__file__).parent / "fixtures" / "backend_workspace_responses.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["mock"] is True
    for example in document["scenarios"].values():
        assistant.WorkspaceAssistantResponse.model_validate(example["response"])


def test_buffer_reference_requires_original_distance(monkeypatch):
    calls = []

    def buffer(*, distance_m):
        calls.append(distance_m)
        return {"type": "FeatureCollection", "features": [{
            "type": "Feature", "id": '["unep_debris_gaza",125.0]',
            "properties": {"distance_m": 125.0},
            "geometry": {"type": "Point", "coordinates": [34, 31]},
        }]}

    monkeypatch.setattr(analysis, "get_population_near_debris_geojson", buffer)
    request = feature_request(
        layer_name="population_near_debris_exposure", id_field="feature_id",
        feature_ids=['["unep_debris_gaza",125.0]'],
    )
    assert client.post("/workspace/features", json=request).status_code == 422
    response = client.post("/workspace/features", json={**request, "distance_m": 125})
    assert response.status_code == 200, response.text
    assert response.json()["features"][0]["id"] == '["unep_debris_gaza",125.0]'
    assert calls == [125.0]


def test_empty_analyses_do_not_hide_aggregate_visualization(monkeypatch):
    fake_assistant(monkeypatch, assistant_result(
        visualization=AssistantVisualization(layers=[_reference()]),
        analyses=[AssistantAnalysis(analysis_id="empty", tool_name="get_debris_by_area", status="available")]
    ))
    response = client.post("/assistant/ask", json={"question": "Show features"})
    assert response.status_code == 200, response.text
    group = response.json()["workspace"]["groups"][0]
    assert group["analysis_id"] is None
    assert group["layers"][0]["status"] == "ready"


def test_native_fid_read_with_real_gpkg(tmp_path, monkeypatch):
    # Exercise the new data-access options against a real synthetic GeoPackage
    # rather than only mocked frames. Dataset configuration remains read-only.
    from rubbleloop.data_access import spatial

    path = tmp_path / "test.gpkg"
    gpd.GeoDataFrame(
        {"debris_0725": [1.0, 2.0, 3.0]},
        geometry=[Point(34.1, 31.1), Point(34.2, 31.2), Point(34.3, 31.3)],
        crs="EPSG:4326",
    ).to_file(path, layer=LAYER, driver="GPKG")
    monkeypatch.setattr(spatial, "_vector_path", lambda *_: path)
    monkeypatch.setattr(workspace, "list_available_layers", lambda _: {LAYER: True})
    response = client.post("/workspace/features", json=feature_request(
        feature_ids=["3", "1", "404"], limit=1,
    ))
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["features"][0]["id"] == 3
    assert payload["matched_count"] == 2
    assert payload["missing_feature_ids"] == ["404"]
    assert payload["next_offset"] == 1
