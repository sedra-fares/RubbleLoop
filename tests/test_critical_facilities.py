"""Check exact facility tags, boundary selection, provenance and matching."""

from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import MultiPolygon, Point, box

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.critical_facilities import (
    CRS84,
    filter_boundary,
    investigate_representations,
    prepare_critical_facilities,
    select_facilities,
)

CATEGORIES = {"healthcare": ["pharmacy", "hospital"], "education": ["school"]}


def frame(tags, shapes, ids=None, names=None, field="fclass"):
    return gpd.GeoDataFrame(
        {"osm_id": ids or [str(i) for i in range(len(tags))], "code": [1] * len(tags),
         "fclass": ["building"] * len(tags) if field == "type" else tags,
         "name": names or [None] * len(tags), **({"type": tags} if field == "type" else {})},
        geometry=shapes, crs=CRS84,
    )


def test_select_only_explicit_tags_and_keep_pharmacy_distinct():
    raw = frame(["pharmacy", "", "yes", "school"], [box(0, 0, 1, 1)] * 4, field="type")
    selected = select_facilities(raw, "type", CATEGORIES, "buildings", "building_polygon")
    assert selected.facility_type.tolist() == ["pharmacy", "school"]
    assert selected.facility_category.tolist() == ["healthcare", "education"]
    assert selected.source_fid.tolist() == [0, 3]
    assert selected.source_layer.tolist() == ["buildings", "buildings"]
    assert selected.name.isna().all()


def test_inclusive_points_and_polygon_components():
    boundary = frame(["gaza"], [box(0, 0, 2, 2)])
    points = frame(["school", "school"], [Point(0, 1), Point(-0.1, 1)])
    assert filter_boundary(points, boundary, "poi_point").index.tolist() == [0]
    polygons = frame(["school", "school"], [box(-1, 0, 1, 1), box(2, 0, 3, 1)])
    clipped = filter_boundary(polygons, boundary, "poi_polygon")
    assert clipped.index.tolist() == [0]
    assert clipped.geometry.iloc[0].equals(box(0, 0, 1, 1))


def test_candidates_keep_repeated_ids_and_nearby_features_unmerged():
    raw_points = frame(["school", "school"], [Point(0.5, 0.5), Point(1.01, 0.5)],
                       ids=["9", "9"], names=["  Cedar School ", None])
    raw_polygons = frame(["school"], [box(0, 0, 1, 1)], ids=["9"], names=["cedar school"])
    points = select_facilities(raw_points, "fclass", CATEGORIES, "points", "poi_point")
    polygons = select_facilities(raw_polygons, "fclass", CATEGORIES, "areas", "poi_polygon")
    report = investigate_representations({"poi_point": points, "poi_polygon": polygons})
    assert len(report["repeated_ids_within_layer"]["poi_point"][0]) == 2
    assert len(report["spatial_candidates"]) == 1
    assert report["spatial_candidates"][0]["same_normalized_name"]
    assert report["spatial_candidates"][0]["status"] == "unresolved"
    assert len(report["shared_numeric_id_candidates"]) == 2
    assert sum(pair["spatial_intersection"] for pair in report["shared_numeric_id_candidates"]) == 1


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    ("left_geometry", "matches", "nonmatch", "relationship"),
    [
        (Point(0, 0), Point(0, 0), Point(0, 0.01), "coincident points"),
        (Point(0, 0), box(0, 0, 1, 1), box(0.01, 0, 1, 1), "point intersects polygon"),
        (box(0, 0, 1, 1), MultiPolygon([box(0.5, 0, 1.5, 1)]),
         box(1, 0, 2, 1), "positive area overlap"),
    ],
)
def test_spatial_matching_uses_both_geometry_types(
    reverse, left_geometry, matches, nonmatch, relationship
):
    left = select_facilities(frame(["school"], [left_geometry]), "fclass", CATEGORIES, "a", "a")
    right = select_facilities(
        frame(["school", "school"], [matches, nonmatch]), "fclass", CATEGORIES, "b", "b"
    )
    sources = {"b": right, "a": left} if reverse else {"a": left, "b": right}
    report = investigate_representations(sources)
    cross_source = [
        candidate for candidate in report["spatial_candidates"]
        if candidate["left"]["source_layer"] != candidate["right"]["source_layer"]
    ]
    assert len(cross_source) == 1
    assert cross_source[0]["relationship"] == relationship
    right_record = cross_source[0]["left" if reverse else "right"]
    assert right_record["source_fid"] == 0
    assert cross_source[0]["status"] == "unresolved"


def test_geopackage_round_trip_keeps_all_representations_and_sibling(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    source = Path(__file__).resolve().parents[1] / "config"
    for name in ("datasets.yaml", "preprocessing.yaml"):
        (config_dir / name).write_bytes((source / name).read_bytes())
    config = load_configuration(tmp_path)
    osm = config.datasets["osm"]
    osm["raw_path"].parent.mkdir(parents=True)
    for key, raw in (
        ("facility_poi_points", frame(["pharmacy"], [Point(0.5, 0.5)])),
        ("facility_poi_polygons", frame(["school"], [box(-1, 0, 1, 1)])),
        ("buildings", frame(["school", ""], [box(0, 0, 0.5, 0.5), box(0, 0, 1, 1)], field="type")),
    ):
        raw.to_file(osm["raw_path"], layer=osm["layers"][key]["source_layer"], index=False)
    output = config.python_outputs["vector_path"]
    output.parent.mkdir()
    frame(["gaza"], [box(0, 0, 2, 2)]).to_file(output, layer="gaza_boundary", index=False)

    report = prepare_critical_facilities(tmp_path)
    assert report["source_counts"]["poi_polygon"]["partial_polygons"] == 1
    points = gpd.read_file(output, layer="critical_facility_points_gaza")
    polygons = gpd.read_file(output, layer="critical_facility_polygons_gaza")
    assert points.facility_type.tolist() == ["pharmacy"]
    assert points.name.isna().all()
    assert polygons.representation.tolist() == ["poi_polygon", "building_polygon"]
    assert polygons.source_layer.tolist() == ["gis_osm_pois_a_free", "gis_osm_buildings_a_free"]
    assert polygons.geometry.iloc[0].equals(box(0, 0, 1, 1))
    assert len(gpd.read_file(output, layer="gaza_boundary")) == 1
