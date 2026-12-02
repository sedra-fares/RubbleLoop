"""Synthetic checks for road lengths and debris boundary sensitivity."""

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import LineString, box

from rubbleloop.validation.road_debris import (
    METRIC_CRS,
    debris_diagnostics,
    debris_intersections,
    intersection_fractions,
    road_class_lengths,
    road_diagnostics,
)


def test_road_length_is_two_dimensional_and_null_is_grouped():
    roads = gpd.GeoDataFrame(
        {"Classification3": [1, None, 3]},
        geometry=[
            LineString([(0, 0, 0), (3, 4, 12)]),
            LineString([(0, 0), (0, 10)]),
            LineString([(0, 0), (5, 0)]),
        ],
        crs=METRIC_CRS,
    )
    report = road_class_lengths(roads)
    rows = {row["classification"]: row for row in report["by_classification"]}
    assert [rows[code]["length_m"] for code in (1, 3, None)] == [5, 5, 10]
    assert rows[1]["percent_classified_length"] == 50
    assert rows[None]["percent_classified_length"] is None
    assert rows[None]["percent_total_length"] == 50
    assert sum(row["length_m"] for row in rows.values()) == report["total_length_m"] == 20


def test_road_comparison_reconciles_excluded_and_shortened_lengths():
    raw = gpd.GeoDataFrame(
        {"OBJECTID": [8, 9], "Classification3": [None, 1]},
        geometry=[LineString([(-2, 0), (-1, 0)]), LineString([(-2, 1), (2, 1)])],
        crs=METRIC_CRS,
    )
    processed = raw.iloc[1:].set_geometry([LineString([(0, 1), (2, 1)])])
    boundary = gpd.GeoDataFrame(geometry=[box(0, 0, 3, 3)], crs=METRIC_CRS)
    report = road_diagnostics(raw, processed, boundary)
    assert report["excluded_records"][0]["classification"] is None
    assert report["excluded_records"][0]["raw_intersects_gaza"] is False
    assert report["shortened_records"][0]["objectid"] == 9
    assert report["excluded_length_m"] == 1
    assert report["retained_net_length_removed_m"] == 2
    assert report["total_net_length_removed_m"] == 3


def test_debris_methods_include_boundary_centroids_and_keep_missing_distinct():
    mask = box(0, 0, 4, 4)
    cells = gpd.GeoDataFrame(
        {"debris_0725": [10, 20, 30, None, 0, 100, 200]},
        geometry=[box(0, 0, 1, 1), box(-1, 1, 1, 2), box(3, 2, 6, 3),
                  box(3, 3, 6, 4), box(1, 1, 2, 2), box(4, 0, 5, 1), box(5, 5, 6, 6)],
        crs=METRIC_CRS,
    )
    analyzed = debris_intersections(cells, mask)
    assert analyzed.center_inside.tolist() == [True, True, False, False, True, False, False]
    assert analyzed.crossing.tolist() == [False, True, True, True, False, False, False]
    assert analyzed.area_fraction.tolist() == pytest.approx([1, 0.5, 1/3, 1/3, 1, 0, 0])
    assert "area_fraction" not in cells
    report = debris_diagnostics(analyzed, mask)
    a, b, c = report["methods"].values()
    assert [m["included"] for m in (a, b, c)] == [5, 3, 5]
    assert [m["unknown"] for m in (a, b, c)] == [1, 0, 1]
    assert [m["zero"] for m in (a, b, c)] == [1, 1, 1]
    assert [m["total_known_tonnes"] for m in (a, b, c)] == pytest.approx([60, 30, 30])
    assert c["crossing_contribution"]["total_known_tonnes"] == pytest.approx(20)
    assert report["uncovered_area_km2"] > 0


@pytest.mark.parametrize(("original", "overlap"), [(0, 0), (1, -0.01), (1, 1.01), (1, np.nan)])
def test_reject_invalid_intersection_fractions(original, overlap):
    with pytest.raises(ValueError):
        intersection_fractions([original], [overlap])


def test_clamp_roundoff_only():
    assert intersection_fractions([1, 1], [-1e-12, 1 + 1e-12]).tolist() == [0, 1]
