"""Synthetic frontend priority tests; no restricted spatial files required."""

from copy import deepcopy
from unittest.mock import Mock

import pytest

from frontend.api_client import APIError
from frontend.priority_view import (
    PRIORITY_PATH, RESIDENTIAL_PATH, area_label, build_priority_map,
    criterion_rows, join_priority_features, load_priority,
    load_residential_features, priority_color, ranking_chart_spec,
    ranking_rows, select_features,
)


@pytest.fixture
def payload():
    weights = {"building_damage": 40, "debris": 30, "population_exposure": 20,
               "critical_facilities_proximity": 10}
    def row(identifier, rank, score, name):
        return {"osm_id": identifier, "name": name, "priority_rank": rank,
                "final_priority_score": score, "building_damage_score": score,
                "debris_score": score, "population_exposure_score": score,
                "critical_facilities_proximity_score": score}
    return {"summary": {"total_residential_areas": 2, "average_priority_score": 50,
                        "weights": weights, "score_scale": {"minimum": 0, "maximum": 100}},
            "weights": weights.copy(), "priority_by_residential_area": [
                row("22", 2, 20, ""), row("11", 1, 80, "<Example>")]}


def feature(identifier, fid="999"):
    return {"type": "Feature", "id": fid, "properties": {"osm_id": identifier},
            "geometry": {"type": "Polygon", "coordinates": [[[34.3, 31.3], [34.31, 31.3],
                          [34.31, 31.31], [34.3, 31.3]]]}}


def page(features, total, truncated):
    return {"type": "FeatureCollection", "features": features, "matched_count": total,
            "feature_count": len(features), "truncated": truncated}


def test_priority_preserves_scores_and_ranks(payload):
    client = Mock()
    client.get.return_value = payload
    summary, rows = load_priority(client)
    client.get.assert_called_once_with(PRIORITY_PATH)
    assert summary == payload["summary"]
    assert [row["priority_rank"] for row in rows] == [1, 2]
    assert [row["final_priority_score"] for row in rows] == [80, 20]
    assert ranking_rows(rows)[0]["Priority score"] == 80


@pytest.mark.parametrize("invalid", [None, [], {}, "invalid"])
def test_invalid_payload(invalid):
    client = Mock()
    client.get.return_value = invalid
    with pytest.raises(ValueError):
        load_priority(client)


@pytest.mark.parametrize("field,value", [
    ("osm_id", "11"), ("priority_rank", 1), ("priority_rank", 3),
    ("final_priority_score", 101), ("final_priority_score", 95),
    ("debris_score", None), ("debris_score", float("nan")),
    ("building_damage_score", -1), ("population_exposure_score", True),
])
def test_invalid_area(payload, field, value):
    payload["priority_by_residential_area"][0][field] = value
    client = Mock()
    client.get.return_value = payload
    with pytest.raises(ValueError):
        load_priority(client)


def test_invalid_weights(payload):
    payload["summary"]["weights"]["debris"] = 0
    client = Mock()
    client.get.return_value = payload
    with pytest.raises(ValueError):
        load_priority(client)


def test_count_mismatch(payload):
    payload["summary"]["total_residential_areas"] = 3
    client = Mock()
    client.get.return_value = payload
    with pytest.raises(ValueError):
        load_priority(client)


def test_empty_priority(payload):
    payload["summary"].update(total_residential_areas=0, average_priority_score=0)
    payload["priority_by_residential_area"] = []
    client = Mock()
    client.get.return_value = payload
    assert load_priority(client)[1] == []


def test_api_error():
    client = Mock()
    client.get.side_effect = APIError("Unavailable", 503)
    with pytest.raises(APIError):
        load_priority(client)


def test_pagination(monkeypatch):
    monkeypatch.setattr("frontend.priority_view.PAGE_SIZE", 1)
    client = Mock()
    client.get.side_effect = [page([feature("22")], 2, True), page([feature("11")], 2, False)]
    assert [f["properties"]["osm_id"] for f in load_residential_features(client)] == ["22", "11"]
    assert [call.args for call in client.get.call_args_list] == [
        (RESIDENTIAL_PATH, {"limit": 1, "offset": 0}),
        (RESIDENTIAL_PATH, {"limit": 1, "offset": 1})]


@pytest.mark.parametrize("pages", [
    [page([feature("22")], 2, False)],
    [page([feature("22")], 2, True), page([feature("22")], 2, False)],
    [page([feature("22")], 2, True), page([feature("11")], 3, False)],
    [page([feature("22")], 1, True)],
])
def test_invalid_pagination(pages):
    client = Mock()
    client.get.side_effect = pages
    with pytest.raises(ValueError):
        load_residential_features(client)


def test_join_uses_osm_id_and_preserves_geometry(payload):
    rows = payload["priority_by_residential_area"]
    features = [feature(11, "1"), feature("22", "2")]
    original = deepcopy(features)
    joined = join_priority_features(rows, features)
    assert features == original
    assert [f["properties"]["rank"] for f in joined] == [1, 2]
    assert joined[0]["properties"]["score"] == "80.00 / 100"
    assert joined[0]["properties"]["area"] == "&lt;Example&gt; (11)"
    assert len(select_features(joined)) == 2
    assert select_features(joined, "22") == [joined[1]]


@pytest.mark.parametrize("features", [[feature("11")], [feature("11"), feature("33")],
                                      [feature("11"), feature("11")]])
def test_join_rejects_wrong_ids(payload, features):
    with pytest.raises(ValueError):
        join_priority_features(payload["priority_by_residential_area"], features)


def test_join_rejects_missing_geometry(payload):
    features = [feature("11"), feature("22")]
    features[0]["geometry"] = None
    with pytest.raises(ValueError):
        join_priority_features(payload["priority_by_residential_area"], features)


@pytest.mark.parametrize("score,color", [(0, "#fff7bc"), (19.99, "#fff7bc"), (20, "#fec44f"),
                                          (40, "#fe9929"), (60, "#d95f0e"), (80, "#993404"), (100, "#993404")])
def test_color_bands(score, color):
    assert priority_color(score) == color


def test_breakdown_and_labels(payload):
    low, high = payload["priority_by_residential_area"]
    assert area_label(low) == "OSM 22"
    assert area_label(high) == "<Example> (11)"
    breakdown = criterion_rows(high, payload["weights"])
    assert [r["Weighted points"] for r in breakdown] == [32, 24, 16, 8]
    assert sum(r["Weighted points"] for r in breakdown) == 80


def test_chart_has_fixed_scale_and_rank_sort():
    spec = ranking_chart_spec()
    assert spec["encoding"]["x"]["scale"]["domain"] == [0, 100]
    assert spec["encoding"]["y"]["sort"] == {"field": "Rank", "order": "ascending"}
    assert "params" not in spec and "selection" not in spec


def test_folium_map_renders(payload):
    joined = join_priority_features(payload["priority_by_residential_area"], [feature("11"), feature("22")])
    rendered = build_priority_map(joined, "11").get_root().render()
    assert "Residential priority scores" in rendered
    assert "80.00 / 100" in rendered
    assert "#1d4ed8" in rendered
    assert "#993404" in rendered
