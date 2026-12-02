"""Extract explicit OSM facility representations and report unresolved overlaps."""

import argparse
import json
from itertools import combinations_with_replacement
from pathlib import Path
from unicodedata import normalize

import geopandas as gpd
import pandas as pd
from pyproj import CRS

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.osm import COVERAGE_TOLERANCE_DEGREES
from rubbleloop.preprocessing.polygons import clip_polygons

SOURCES = {
    "poi_point": ("facility_poi_points", "fclass"),
    "poi_polygon": ("facility_poi_polygons", "fclass"),
    "building_polygon": ("buildings", "type"),
}
CRS84 = CRS.from_user_input("OGC:CRS84")


def select_facilities(raw, field, categories, source_layer, representation):
    """Select only explicit tags and keep native IDs and source attributes."""
    tags = {tag: category for category, types in categories.items() for tag in types}
    selected = raw.loc[raw[field].isin(tags)].copy()
    return selected.assign(
        source_fid=selected.index,
        source_layer=source_layer,
        representation=representation,
        facility_type=selected[field],
        facility_category=selected[field].map(tags),
    )


def filter_boundary(selected, boundary, representation):
    if representation == "poi_point":
        return selected.loc[selected.geometry.covered_by(boundary.geometry.iloc[0])].copy()
    return clip_polygons(selected, boundary)


def _name(value):
    return " ".join(normalize("NFC", value).casefold().split()) if isinstance(value, str) else ""


def _counts(frame):
    return {str(key): int(count) for key, count in frame.facility_type.value_counts().sort_index().items()}


def _identifier(row):
    return {
        "source_layer": row.source_layer,
        "source_fid": int(row.source_fid),
        "representation": row.representation,
        "osm_id": str(row.osm_id) if pd.notna(row.osm_id) else None,
        "facility_type": row.facility_type,
        "name": row["name"] if pd.notna(row["name"]) else None,
    }


def _spatial_relationship(left, right):
    types = {left.geom_type, right.geom_type}
    polygon_types = {"Polygon", "MultiPolygon"}
    if types == {"Point"} and left.equals(right):
        return "coincident points"
    if "Point" in types and types & polygon_types and left.intersects(right):
        return "point intersects polygon"
    if types <= polygon_types and left.intersection(right).area > 0:
        return "positive area overlap"
    return None


def investigate_representations(frames):
    """Report spatial candidates and repeated IDs without consolidating records."""
    repeated = {}
    for name, frame in frames.items():
        ids = frame.loc[frame.osm_id.notna()]
        repeated[name] = [
            [_identifier(row) for _, row in group.iterrows()]
            for _, group in ids.loc[ids.osm_id.duplicated(keep=False)].groupby("osm_id")
        ]

    overlaps, numeric_ids, statistics = [], [], {}
    for (left_name, left), (right_name, right) in combinations_with_replacement(frames.items(), 2):
        pair_name = f"{left_name} / {right_name}"
        left_pos, right_pos = right.sindex.query(left.geometry, predicate="intersects")
        same_layer = left_name == right_name
        same_type, same_name_type, count = 0, 0, 0
        for i, j in zip(left_pos, right_pos):
            if same_layer and i >= j:
                continue
            a, b = left.iloc[i], right.iloc[j]
            relationship = _spatial_relationship(a.geometry, b.geometry)
            if relationship is None:
                continue
            name_match = bool(_name(a["name"])) and _name(a["name"]) == _name(b["name"])
            type_match = a.facility_type == b.facility_type
            same_type += int(type_match)
            same_name_type += int(name_match and type_match)
            count += 1
            overlaps.append({
                "left": _identifier(a), "right": _identifier(b),
                "relationship": relationship,
                "same_type": bool(type_match), "same_normalized_name": name_match,
                "status": "unresolved",
            })

        numeric_count = 0
        if not same_layer:
            left_ids = left.loc[left.osm_id.notna()]
            right_ids = right.loc[right.osm_id.notna()]
            pairs = left_ids[["osm_id", "source_fid"]].merge(
                right_ids[["osm_id", "source_fid"]], on="osm_id", suffixes=("_left", "_right")
            )
            left_lookup, right_lookup = left.set_index("source_fid", drop=False), right.set_index("source_fid", drop=False)
            for row in pairs.itertuples(index=False):
                a, b = left_lookup.loc[row.source_fid_left], right_lookup.loc[row.source_fid_right]
                numeric_ids.append({
                    "left": _identifier(a), "right": _identifier(b),
                    "same_geometry": bool(a.geometry.equals(b.geometry)),
                    "spatial_intersection": bool(a.geometry.intersects(b.geometry)),
                    "same_type": bool(a.facility_type == b.facility_type),
                    "same_normalized_name": bool(_name(a["name"])) and _name(a["name"]) == _name(b["name"]),
                    "status": "unresolved",
                })
            numeric_count = len(pairs)
        statistics[pair_name] = {
            "spatial_pairs": count, "same_type_pairs": same_type,
            "same_nonblank_name_and_type_pairs": same_name_type, "same_numeric_id_pairs": numeric_count,
        }
    return {
        "comparison_counts": statistics,
        "repeated_ids_within_layer": repeated,
        "spatial_candidates": overlaps,
        "shared_numeric_id_candidates": numeric_ids,
    }


def _validate_saved(saved, expected, mask, geometry_type):
    if saved.crs != CRS84 or not (
        saved.geom_type.eq(geometry_type) & saved.geometry.is_valid & ~saved.geometry.is_empty
    ).all():
        raise ValueError(f"Expected valid {geometry_type} facilities in OGC:CRS84")
    coverage = mask if geometry_type == "Point" else mask.buffer(COVERAGE_TOLERANCE_DEGREES)
    if not saved.geometry.covered_by(coverage).all():
        raise ValueError("Saved facilities extend outside Gaza")
    keys = ["source_layer", "source_fid"]
    saved, expected = (
        f.set_index(keys).sort_index() for f in (saved, expected)
    )
    if not saved.index.is_unique or not saved.index.equals(expected.index) or not (
        saved.drop(columns=saved.geometry.name).equals(expected.drop(columns=expected.geometry.name))
        and saved.geometry.geom_equals(expected.geometry).all()
    ):
        raise ValueError("Saved facility IDs, attributes, or geometries differ from filtered and clipped sources")


def prepare_critical_facilities(repository_root: str | Path) -> dict:
    root = Path(repository_root).resolve()
    config = load_configuration(root)
    selection = config.preprocessing["boundary"]
    layer = config.datasets[selection["dataset"]]["layers"][selection["layer"]]
    output = config.python_outputs["vector_path"]
    boundary = gpd.read_file(output, layer=layer["output_layer"]).to_crs(CRS84)
    if len(boundary) != 1 or not (
        boundary.geom_type.isin(["Polygon", "MultiPolygon"])
        & boundary.geometry.is_valid & ~boundary.geometry.is_empty
    ).all():
        raise ValueError("Expected the valid Gaza boundary produced by DE-007")
    mask = boundary.geometry.iloc[0]
    osm = config.datasets["osm"]
    categories = osm["facility_categories"]
    frames, stats = {}, {}
    for representation, (key, field) in SOURCES.items():
        layer = osm["layers"][key]
        raw = gpd.read_file(osm["raw_path"], layer=layer["source_layer"], fid_as_index=True)
        if raw.crs != CRS84:
            raise ValueError(f"Expected OGC:CRS84 for {layer['source_layer']}")
        selected = select_facilities(raw, field, categories, layer["source_layer"], representation)
        intersecting = selected.loc[selected.geometry.intersects(mask)]
        filtered = filter_boundary(intersecting, boundary, representation)
        frames[representation] = filtered
        stats[representation] = {
            "regional_tagged": _counts(selected),
            "gaza_intersections": _counts(intersecting),
            "saved": _counts(filtered),
            "partial_polygons": 0 if representation == "poi_point" else int(
                (~intersecting.loc[filtered.index].geometry.covered_by(mask)).sum()
            ),
            "regional_repeated_id_rows": int(selected.osm_id.dropna().duplicated().sum()),
            "saved_repeated_id_rows": int(filtered.osm_id.dropna().duplicated().sum()),
            "missing_names": sum(not _name(value) for value in filtered["name"]),
            "exactly_covered": int(filtered.geometry.covered_by(mask).sum()),
        }

    points = frames["poi_point"]
    polygons = gpd.GeoDataFrame(pd.concat(
        [frames["poi_polygon"], frames["building_polygon"]], ignore_index=True
    ), crs=CRS84)
    report = investigate_representations(frames)
    planned = (
        (osm["layers"]["facility_poi_points"]["output_layer"], points, "Point"),
        (osm["layers"]["facility_poi_polygons"]["output_layer"], polygons, "MultiPolygon"),
    )
    for name, expected, geometry_type in planned:
        _validate_saved(expected, expected, mask, geometry_type)
    for name, expected, geometry_type in planned:
        expected.to_file(output, layer=name, driver="GPKG", index=False)
        _validate_saved(gpd.read_file(output, layer=name), expected, mask, geometry_type)
    report["source_counts"] = stats
    diagnostics = root / "data/metadata/de015-facility-matches.json"
    diagnostics.parent.mkdir(parents=True, exist_ok=True)
    diagnostics.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"source_counts": stats, "comparison_counts": report["comparison_counts"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    print(json.dumps(prepare_critical_facilities(parser.parse_args().repository_root), indent=2))


if __name__ == "__main__":
    main()
