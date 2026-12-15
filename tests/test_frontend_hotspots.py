"""Synthetic tests for hotspot API integration and feature joins."""

import pytest

from frontend.hotspots_view import (
    NOISE_COLOR, cluster_color, filter_features, join_assignments,
    load_debris_features, load_hotspots, ranked_clusters,
)


def feature(fid):
    return {"id": str(fid), "type": "Feature", "geometry": {"type": "Point", "coordinates": [34.3, 31.3]}}


def page(ids, total, truncated):
    return {"type": "FeatureCollection", "features": [feature(i) for i in ids], "matched_count": total, "feature_count": len(ids), "truncated": truncated}


class FakeClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def get(self, path, params):
        self.calls.append((path, params))
        return next(self.responses)


@pytest.fixture
def result():
    return {"algorithm": "DBSCAN", "eps": 250, "min_samples": 5, "crs": "EPSG:32636", "total_cells": 3, "cluster_count": 1, "noise_cells": 1,
            "clusters": [{"cluster_id": 2}], "assignments": [
                {"source_id": 7, "cluster_id": 2, "debris_tonnes": 20.5},
                {"source_id": 9, "cluster_id": -1, "debris_tonnes": None},
                {"source_id": 8, "cluster_id": 2, "debris_tonnes": 0.0},
            ]}


def test_analysis_parameters(result):
    client = FakeClient([result])
    assert load_hotspots(client, 250, 5) == result
    assert client.calls == [("/analysis/hotspots", {"eps": 250, "min_samples": 5})]


def test_invalid_analysis():
    with pytest.raises(ValueError):
        load_hotspots(FakeClient([{}]), 250, 5)


def test_geometry_pages(monkeypatch):
    monkeypatch.setattr("frontend.hotspots_view.PAGE_SIZE", 2)
    client = FakeClient([page([7, 8], 3, True), page([9], 3, False)])
    assert [f["id"] for f in load_debris_features(client)] == ["7", "8", "9"]
    assert [params for _, params in client.calls] == [{"limit": 2, "offset": 0}, {"limit": 2, "offset": 2}]


@pytest.mark.parametrize("pages", [
    [page([7], 2, False)],
    [page([7], 2, True), page([7], 2, False)],
    [page([7], 2, True), page([8], 3, True)],
])
def test_reject_incomplete_or_inconsistent_pages(pages):
    with pytest.raises(ValueError):
        load_debris_features(FakeClient(pages))


def test_join_uses_native_ids_not_position(result):
    joined = join_assignments(result, [feature(9), feature(8), feature(7)])
    assert [f["properties"]["cluster_id"] for f in joined] == [-1, 2, 2]
    assert [f["properties"]["debris"] for f in joined] == ["Unknown estimate", "0.00 tonnes", "20.50 tonnes"]
    assert joined[0]["properties"]["color"] == NOISE_COLOR
    assert joined[1]["properties"]["color"] == cluster_color(2)
    assert len(filter_features(joined, show_noise=False)) == 2
    assert len(filter_features(joined, selected_cluster=-1, show_noise=False)) == 1
    assert len(filter_features(joined, selected_cluster=2)) == 2


def test_reject_mismatched_ids(result):
    with pytest.raises(ValueError):
        join_assignments(result, [feature(7), feature(8), feature(10)])


def test_rank_clusters():
    result = {"clusters": [
        {"cluster_id": 1, "known_debris_cells": 0, "total_known_debris_tonnes": 0},
        {"cluster_id": 2, "known_debris_cells": 1, "total_known_debris_tonnes": 0},
        {"cluster_id": 3, "known_debris_cells": 2, "total_known_debris_tonnes": 100},
    ]}
    assert [row["cluster_id"] for row in ranked_clusters(result)] == [3, 2, 1]
