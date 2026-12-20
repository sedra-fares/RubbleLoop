"""Frontend contract adapters, rendering, state and unsupported results."""

from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from frontend.assistant_view import text_direction
from frontend.response_view import analysis_groups, coverage_note, visualization_for
from frontend.spatial_results import cluster_shapes, collection, enrich_damage, priority_shapes
from frontend.workspace_state import viewport_id

AREA = {"area_type": "locality", "area_code": "123"}
METRIC = {"label": "Debris", "value": 15, "unit": "tonnes"}


def reply(*items):
    return dict(success=True, validation=dict(is_valid=True, has_evidence=True,
                requires_clarification=False), analyses=list(items), visualization=None)


def group(number, status="available", **data):
    return dict(analysis_id=f"analysis-{number}", tool_name="get_debris_by_area",
                status=status, **data)


def test_live_area_only_never_infers_metrics_or_child():
    data = reply(group(1, areas=[AREA]))
    data["answer"] = "15 tonnes in District 4"
    assert visualization_for(data) == dict(areas=[AREA | {"name": None}], layers=[], metrics=[], limitations=[])


def test_failed_group_cannot_supply_geometry_or_metrics():
    data = reply(group(1, "failed", areas=[AREA], metrics=[METRIC]), group(2, metrics=[METRIC]))
    data["analysis_coverage"] = dict(status="partial", covered_requirements=["debris"],
                                     missing_requirements=["roads"])
    assert "Missing · roads" in coverage_note(data)
    assert visualization_for(data, "analysis-1") == {}
    assert visualization_for(data)["areas"] == []
    assert visualization_for(data)["metrics"] == [METRIC]
    assert [g["status"] for g in analysis_groups(data)] == ["failed", "available"]


def test_comparison_separates_groups_and_does_not_duplicate_legacy_totals():
    data = reply(group(1, metrics=[METRIC]), group(2, metrics=[METRIC | {"value": 0}]))
    data["visualization"] = {"metrics": [METRIC]}
    metrics = visualization_for(data)["metrics"]
    assert len(metrics) == 2
    assert [metric["_analysis_id"] for metric in metrics] == [
        "analysis-1", "analysis-2",
    ]
    assert visualization_for(data, "analysis-2")["metrics"][0]["value"] == 0
    data["validation"]["requires_clarification"] = True
    assert not analysis_groups(data) and not visualization_for(data)


def test_selected_analysis_exposes_only_its_scalar_records():
    data = reply(
        group(1, records=[{"area_code": "123", "population": 10}]),
        group(2, records=[{"area_code": "456", "population": 20}]),
    )

    assert visualization_for(data, "analysis-2")["records"] == [
        {"area_code": "456", "population": 20}
    ]
    assert visualization_for(data)["records"] == [
        {"area_code": "123", "population": 10, "_analysis_id": "analysis-1"},
        {"area_code": "456", "population": 20, "_analysis_id": "analysis-2"},
    ]


@pytest.mark.parametrize("value,expected", [
    ("123 جباليا (UNEP)", "rtl"), ("**هل** Gaza", "rtl"), ("Gaza غزة", "ltr"), ("123", "ltr"),
])
def test_first_strong_direction(value, expected):
    assert text_direction(value) == expected


def test_viewport_scoped_to_target_not_label():
    def key(mode="Explore map", area=AREA, selection=None):
        return viewport_id("url", mode, [area], [], selection)
    assert key() == key(area=AREA | {"name": "مدينة"})
    assert len({key(), key("Assistant results"), key(area=AREA | {"area_code": "124"}),
                key(selection=10)}) == 4


def response(layer, **props):
    return {"type": "FeatureCollection", "layer_name": layer, "feature_count": 1,
            "truncated": False, "features": [{"id": 17, "type": "Feature", "properties": props,
            "geometry": {"type": "Polygon", "coordinates": [[[1, 1], [2, 1], [1, 2], [1, 1]]]}}]}


def test_enrichment_preserves_source_fid_and_classification():
    client = Mock()
    client.get.return_value = response("road_damage_proximity", OBJECTID=42, DamageStatus=0)
    source = response("roads", OBJECTID=42, Classification3=3)
    source["features"][0]["id"] = 9
    actual = enrich_damage(client, "unosat_roads_gaza", source)["features"][0]
    assert actual["id"] == 9
    assert actual["properties"] == dict(OBJECTID=42, Classification3=3, DamageStatus=0)
    source["features"][0]["properties"]["OBJECTID"] = 17
    with pytest.raises(ValueError):
        enrich_damage(client, "unosat_roads_gaza", source)


@pytest.mark.parametrize("bad", [{"truncated": True}, {"feature_count": 2}, {"layer_name": "priority"}])
def test_incomplete_geojson_rejected(bad):
    client = Mock()
    client.get.return_value = response("building_damage", OBJECTID=10) | bad
    with pytest.raises(ValueError):
        collection(client, "buildings")


def test_cluster_polygons_validate_backend_ids_counts_and_missing_values():
    client = Mock()
    client.get.return_value = response("debris_hotspots", cluster_id=0, cell_count=5,
                                       total_debris_tonnes=None)
    result = dict(eps=250, min_samples=5, cluster_count=1, clusters=[dict(cluster_id=0, cell_count=5)])
    feature = cluster_shapes(client, result, True)[0]
    assert feature["properties"]["debris"] == "Unknown estimate"
    client.get.assert_called_with("/analysis/hotspots/geojson", {"eps": 250, "min_samples": 5})
    result["clusters"][0]["cell_count"] = 9
    with pytest.raises(ValueError):
        cluster_shapes(client, result, True)


def test_priority_rejects_inconsistent_scores():
    client = Mock()
    client.get.return_value = response("residential_priority", osm_id="2", priority_rank=1,
                                       final_priority_score=99)
    with pytest.raises(ValueError, match="disagree"):
        priority_shapes(client, [dict(osm_id="2", name="Test", priority_rank=1, final_priority_score=67)])


def test_partial_response_renders_chart_and_failure_without_provider():
    app = AppTest.from_string("""
from frontend.workspace_view import results_panel, ASSISTANT
from frontend.workspace_map import WorkspaceMap
visualization = {"metrics": [
    {"label": "Area A", "value": 0, "unit": "tonnes",
     "comparison_group": "estimated_debris_by_area", "_analysis_id": "analysis-1"},
    {"label": "Area B", "value": 5, "unit": "tonnes",
     "comparison_group": "estimated_debris_by_area", "_analysis_id": "analysis-2"},
], "records": [
    {"area_code": "a", "debris_tonnes": 0, "_analysis_id": "analysis-1"},
    {"area_code": "b", "debris_tonnes": 5, "_analysis_id": "analysis-2"},
]}
results_panel([("chart", "Area A", 0, "tonnes"), ("chart", "Area B", 5, "tonnes")], [],
              ASSISTANT, WorkspaceMap(None), visualization, [], True, None,
              [dict(id="2", status="failed", tool="get_road_damage", metrics=[], layers=[], areas=[])],
              "Coverage · Partial | Missing · roads")
""").run()
    assert not app.exception
    assert len(app.get("vega_lite_chart")) == 1
    assert "analysis-1" in str([item.value for item in app.get("html")])
    assert any("failed" in c.value for c in app.caption)
    assert any("Missing" in c.value for c in app.caption)


def test_road_reference_subset_is_clearly_disclosed():
    app = AppTest.from_string("""
from frontend.workspace_view import results_panel, ASSISTANT
from frontend.workspace_map import WorkspaceMap
results_panel([], [], ASSISTANT, WorkspaceMap(None), {"metrics": []}, [],
              True, None, [dict(
                  id="analysis-1", status="available", tool="get_road_damage",
                  metrics=[], layers=[], areas=[],
                  limitations=["Map references cover only the first 5,000 road segments; aggregate metrics cover all segments."],
              )], "")
""").run()
    assert not app.exception
    assert any("not complete or statistically representative" in item.value
               for item in app.warning)


def test_same_unit_different_measurements_do_not_chart():
    app = AppTest.from_string("""
from frontend.workspace_view import results_panel, ASSISTANT
from frontend.workspace_map import WorkspaceMap
visualization = {"metrics": [
    {"label": "Road length", "value": 100, "unit": "metres",
     "comparison_group": "road_length"},
    {"label": "Search radius", "value": 100, "unit": "metres",
     "comparison_group": "search_radius"},
]}
results_panel([], [], ASSISTANT, WorkspaceMap(None), visualization, [],
              True, None, [], "")
""").run()
    assert not app.exception
    assert not app.get("vega_lite_chart")
    assert any("same-meaning" in item.value for item in app.info)


def test_hotspot_settings_survive_navigation(monkeypatch):
    from frontend.api_client import APIClient
    from frontend import workspace_view
    from frontend.workspace_map import WorkspaceMap
    monkeypatch.setattr(APIClient, "get", lambda self, path: {"status": "ok", "ready": False})
    monkeypatch.setattr(workspace_view, "cached_get", lambda *a: {})
    monkeypatch.setattr(workspace_view, "build_workspace_map", lambda *a, **k: WorkspaceMap(None))
    monkeypatch.setattr(workspace_view, "st_folium", lambda *a, **k: None)
    monkeypatch.setattr(workspace_view, "load_analysis", lambda base, mode, eps, samples, dissolved:
        ([], [], [], dict(eps=eps, min_samples=samples, crs="test", clusters=[], noise_cells=0)))
    app = AppTest.from_file(Path("frontend/app.py").resolve())
    app.query_params["page"] = "workspace"
    app.run().selectbox[0].select("Debris hotspots").run()
    app.number_input[0].set_value(375.0).run()
    app.number_input[1].set_value(9).run()
    app.selectbox[0].select("Assistant results").run()
    app.selectbox[0].select("Debris hotspots").run()
    assert not app.exception
    assert [box.value for box in app.number_input] == [375.0, 9]


def test_failed_scope_explains_error_without_moving_map():
    data = reply(group(1, "failed", areas=[AREA], limitations=["Missing input"]))
    failure = analysis_groups(data)[0]
    assert failure["areas"][0]["area_code"] == "123"
    assert failure["limitations"] == ["Missing input"]
    assert not visualization_for(data)
    data["analyses"] = 4
    assert not visualization_for(data)


def test_missing_geometry_keeps_confirmed_totals(monkeypatch):
    from frontend import workspace_view as view
    result = dict(eps=100, min_samples=3, total_cells=2, cluster_count=0, noise_cells=2, clusters=[])
    monkeypatch.setattr(view, "load_hotspots", lambda *args: result)
    monkeypatch.setattr(view, "cluster_shapes", Mock(side_effect=ValueError("inconsistent geometry")))
    metrics, rows, features, _ = view.load_analysis("http://test.invalid", view.HOTSPOTS, 100, 3)
    assert [m[2] for m in metrics] == [0, 2, 2]
    assert rows == [] and features is None


def test_missing_reference_with_visible_boundary_is_area_only(monkeypatch):
    from frontend import workspace_map as maps
    layer = maps.DEBRIS
    data = response("boundary", name="Test")
    monkeypatch.setattr(maps, "cached_get", lambda url, path, params=None:
                        {layer: True} if path == "/layers" else data)
    monkeypatch.setattr(maps, "feature_window", lambda *a: ({"features": [], "matched_count": 0}, False))
    ref = dict(layer_name=layer, id_field="source_fid", feature_ids=["5"])
    view = maps.build_workspace_map("test", True, {layer: "Debris", maps.BOUNDARY: "Gaza"},
                                    dict(areas=[AREA], layers=[ref]), [], selected_layers=[layer])
    assert view.result_available and not view.features_mapped
    assert any("No matching" in warning for warning in view.warnings)


def test_workspace_priority_ranking_renders_all_rows_and_calculations():
    app = AppTest.from_string("""
from frontend.workspace_view import results_panel, PRIORITIES
from frontend.workspace_map import WorkspaceMap
rows = [{"Rank": rank, "Residential Area": f"Area {rank:03d}", "Priority score": 1}
        for rank in range(1, 51)]
rows[0]["Residential Area"] = "<Example>"
results_panel([], rows, PRIORITIES, WorkspaceMap(None), {}, [], True,
              {"label": "Selected area", "criteria": [{"Criterion": "Debris", "Calculation": 0}]},
              [], "")
""").run()
    assert not app.exception
    assert not app.dataframe
    html = [node.value for node in app.get("html")]
    ranking = next(table for table in html if 'aria-label="Priority ranking"' in table)
    assert ranking.count("<tr>") == 51
    assert "Area 050" in ranking and "&lt;Example&gt;" in ranking
    assert any("Calculation" in table and '>0</td>' in table for table in html)



def test_independent_tables_keep_population_methods_and_identifiers_readable():
    from frontend.workspace_view import record_display

    row = {"_analysis_id": "a", "osm_id": "00012", "estimated_population": 41.567899,
           "all_touched_estimated_population": 55.0, "valid_pixel_count": 0}
    assert record_display(row) == {
        "OSM ID": "00012", "Pixel-center estimate (people)": "41.5679",
        "All-touched estimate (people)": "55", "Valid pixel count": 0,
    }
    assert row["estimated_population"] == 41.567899
