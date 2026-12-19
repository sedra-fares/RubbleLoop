"""Regression tests for the consolidated Streamlit entry point."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from frontend.api_client import APIClient, APIError
from frontend.components import metric_cards
from frontend.overview_view import overview_metrics
from frontend.workspace_map import matching_features
from frontend.workspace_view import visualization_for


def test_two_page_navigation_and_conversation_state(monkeypatch):
    def offline(*args, **kwargs):
        raise APIError("offline")

    monkeypatch.setattr(APIClient, "get", offline)
    app = AppTest.from_file(Path("frontend/app.py").resolve()).run()
    assert not app.exception
    assert [button.label for button in app.button[:2]] == ["Overview", "AI Workspace"]
    assert any(
        "Unavailable" in node.value for node in app.get("html")
    )

    app.button(key="rl_explore").click().run()
    assert not app.exception
    assert app.query_params["page"] == "workspace"
    assert app.chat_input[0].disabled
    state = app.session_state["rubbleloop_assistant_conversations"]
    conversation = next(iter(state.values()))
    conversation["turns"].append({"question": "مرحبا", "reply": None, "problem": "Offline"})

    app.button(key="rl_nav_overview").click().run()
    app.button(key="rl_nav_workspace").click().run()
    assert not app.exception
    assert len(app.chat_message) == 2
    assert app.text[0].value == "مرحبا"

    app.button(key="rl_new").click().run()
    assert not app.exception
    assert not app.chat_message


def test_overview_partial_data_and_true_zero():
    def fetch(path):
        if path == "/analysis/debris":
            return {"total_known_debris_tonnes": 0}
        if path.endswith("/metadata"):
            return {"feature_count": 62500}
        if path == "/analysis/building-damage":
            return {"total_buildings": False}
        raise APIError("unavailable")

    cards = overview_metrics(fetch)
    assert [card[2] for card in cards] == [0, None, 62500, None]
    assert metric_cards(cards).count("Unavailable") == 2


def test_live_visualization_validates_provenance_and_ignores_proposed_fixture_fields():
    import json

    scenario = json.loads(Path("tests/fixtures/geoai_responses.json").read_text())["scenarios"]["debris"]
    assert visualization_for(scenario)["layers"] == scenario["visualization"]["layers"]

    area = {"area_type": "locality", "area_code": "001", "name": "Example"}
    ref = {"layer_name": "unep_debris_gaza", "id_field": "source_fid", "feature_ids": ["2"]}
    reply = {
        "success": True,
        "validation": {"has_evidence": True, "requires_clarification": False},
        "visualization": {
            "areas": [area, {"area_type": "fake", "area_code": "003"}],
            "layers": ["legacy_layer_name", ref],
            "metrics": [
                {"label": "Debris", "value": None, "unit": "tonnes"},
                {"label": "Invalid", "value": float("nan"), "unit": "tonnes"},
            ],
        },
    }
    view = visualization_for(reply)
    assert view["areas"] == [area]
    assert view["layers"] == [ref]
    assert len(view["metrics"]) == 1
    assert view["metrics"][0]["value"] is None
    reply["validation"]["requires_clarification"] = True
    assert visualization_for(reply) == {}


def test_feature_reference_joins_by_declared_source_identifier():
    data = {"features": [
        {"id": "2", "properties": {"OBJECTID": 4}},
        {"id": "3", "properties": {"OBJECTID": 2}},
        {"id": "4", "properties": {}},
    ]}
    assert matching_features(data, [{"id_field": "source_fid", "feature_ids": ["2"]}]) == data["features"][:1]
    assert matching_features(data, [{"id_field": "OBJECTID", "feature_ids": ["2"]}]) == data["features"][1:2]


def test_exploration_cascades_without_chat_or_provider(monkeypatch):
    from frontend import workspace_map, workspace_view

    calls = []

    def fetch(base, path, params=None):
        calls.append((path, params))
        if path == "/layers":
            return {"osm_roads_gaza": True, "gaza_boundary": True}
        if path.endswith("/features") or path == "/areas/geometry":
            return {"type": "Feature", "properties": {},
                    "geometry": {"type": "Point", "coordinates": [34.4, 31.4]}}
        code = {"/areas/governorates": "governorate_code", "/areas/localities": "locality_code",
                "/areas/neighborhoods": "neighborhood_code"}[path]
        return [{code: "1", "name": "Example"}]

    monkeypatch.setattr(APIClient, "get", lambda self, path: {"status": "ok"} if path == "/health"
                        else {"ready": False, "status": "unavailable"})
    monkeypatch.setattr(APIClient, "post", lambda *args: calls.append(("POST", None)))
    monkeypatch.setattr("frontend.map_view.cached_get", fetch)
    monkeypatch.setattr(workspace_map, "cached_get", fetch)
    monkeypatch.setattr(workspace_view, "cached_get", fetch)
    app = AppTest.from_file(Path("frontend/app.py").resolve())
    app.query_params["page"] = "workspace"
    app.run().selectbox[0].select("Explore map").run()
    assert app.chat_input[0].disabled
    assert [box.label for box in app.selectbox[1:]] == ["Governorate", "Locality", "Neighborhood"]
    for index in (1, 2, 3):
        app.selectbox[index].select_index(1).run()
    assert ("/areas/geometry", {"area_type": "neighborhood", "area_code": "1"}) in calls
    app.multiselect[0].set_value([]).run()
    assert not app.exception
    assert not app.multiselect[0].value
    app.selectbox[0].select("Assistant results").run()
    app.selectbox[0].select("Explore map").run()
    assert not app.exception
    assert [box.value for box in app.selectbox[1:]] == ["1", "1", "1"]
    assert app.multiselect[0].value == []
    assert ("POST", None) not in calls


def test_provider_failure_clears_previous_result(monkeypatch):
    from frontend.assistant_view import STATE_KEY
    monkeypatch.setattr(APIClient, "get", lambda *args: {"status": "offline"})
    app = AppTest.from_file(Path("frontend/app.py").resolve())
    app.query_params["page"] = "workspace"
    app.run()
    state = next(iter(app.session_state[STATE_KEY].values()))
    state["turns"].append({"question": "Roads", "problem": None, "reply": {
        "success": False, "error": {"code": "rate_limit", "retryable": True, "message": "Try later"}}})
    app.run()
    assert not app.exception
    assert app.error[0].value == "Try later"
    assert any("No mapped result" in item.value for item in app.caption)
    assert not any("Results on map" in item.value for item in app.get("html"))


def test_manual_window_uses_selected_geometry_and_limit(monkeypatch):
    from frontend import workspace_map
    requests = []

    def fetch(base, layer, params):
        requests.append(params)
        return {"features": [{"id": 1}], "matched_count": 300, "truncated": True}

    monkeypatch.setattr(workspace_map, "load_map_collection", fetch)
    area = {"area_type": "locality", "area_code": "003"}
    data, limited = workspace_map.feature_window("url", "osm_roads_gaza", "bbox", [area], [], 100)
    assert requests == [{**area, "limit": 100, "offset": 0}]
    assert limited and data["matched_count"] == 300


def test_manual_popup_and_single_layer_picker():
    import folium
    from frontend.map_view import add_spatial_layer

    spatial = folium.Map()
    collection = {"features": [{"id": "7", "properties": {"name": "<example>"},
                                "geometry": {"type": "Point", "coordinates": [34.4, 31.4]}}]}
    add_spatial_layer(spatial, "osm_buildings_gaza", "Buildings", collection, inspect=True)
    html = spatial.get_root().render()
    assert "bindPopup" in html and "bindTooltip" in html and "Source ID" in html
    assert r"\u0026lt;example\u0026gt;" in html and "L.control.layers(" not in html
