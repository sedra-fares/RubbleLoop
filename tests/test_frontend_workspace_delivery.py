"""Official delivery indexes, exact pagination and Overview display."""
import json
from pathlib import Path

from frontend.overview_view import workspace_overview
from frontend.workspace_delivery import APIClient, delivery_selection, exact_features


def scenarios():
    return json.loads(Path("tests/fixtures/geoai_responses.json").read_text())["scenarios"]


def test_profiles_and_references_are_associated_with_their_own_group():
    case = scenarios()["multiple_analyses"]
    first, second = case["workspace"]["groups"]
    for group in (first, second):
        areas, refs, sources, warnings, focus = delivery_selection(case, group["analysis_id"])
        assert areas and sources and focus and not warnings
        ref, profile = refs[0]
        assert profile["layer_index"] == 0
        assert ref in next(a for a in case["analyses"] if a["analysis_id"] == group["analysis_id"])["layers"]
    assert delivery_selection(scenarios()["clarification"], None)[1] == []
    assert delivery_selection(scenarios()["unsupported_geometry"], None)[3]


def test_exact_request_preserves_parameters_across_pages(monkeypatch):
    ref = dict(layer_name="debris_hotspots", id_field="cluster_id", feature_ids=["0", "3", "8"],
               eps=275, min_samples=7, map_profiles=[{"should_not_be_sent": True}])
    requests = []

    def post(client, path, body):
        assert path == "/workspace/features"
        requests.append(body)
        offset = body["offset"]
        return dict(crs="EPSG:4326", layer_name="debris_hotspots", offset=offset,
                    feature_count=1, matched_count=2, features=[dict(id=offset, geometry={"type": "Point"})],
                    truncated=offset == 0, next_offset=1 if not offset else None, missing_feature_ids=["8"],
                    bounds=dict(south=31, west=34, north=32, east=35), source_ids=["unep"])

    monkeypatch.setattr(APIClient, "post", post)
    page, bounds, missing, sources, total = exact_features("http://fixture.invalid", ref)
    assert len(page["features"]) == total == 2
    assert missing == ["8"] and sources == ["unep"] and bounds[-1] == [32, 35]
    assert [b["offset"] for b in requests] == [0, 1]
    for body in requests:
        assert body["eps"] == 275 and body["min_samples"] == 7
        assert body["feature_ids"] == ref["feature_ids"] and "map_profiles" not in body


def test_official_overview_preserves_zero_and_population_scope():
    cards = workspace_overview({"sections": [
        {"key": "debris", "status": "available", "metrics": [{"key": "total_known_debris_tonnes", "value": 0}]},
        {"key": "population_exposure", "status": "available",
         "metrics": [{"key": "total_estimated_population", "value": 12}]},
    ]})
    assert [c[2] for c in cards] == [0, None, None, 12]
    assert "mapped zones only" in cards[-1][3]


def test_combined_delivery_keeps_each_profile_and_reference_pair():
    reply = scenarios()["multiple_analyses"]
    all_areas, all_layers, sources, warnings, focus = delivery_selection(reply, None)
    groups = reply["workspace"]["groups"]
    first = delivery_selection(reply, groups[0]["analysis_id"])
    second = delivery_selection(reply, groups[1]["analysis_id"])
    assert all_layers == first[1] + second[1]
    assert all(area in all_areas for area in first[0] + second[0])
    assert focus and sources and not warnings
