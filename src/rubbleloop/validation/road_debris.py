"""Measure UNOSAT road lengths and compare UNEP boundary attribution rules."""

import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely import area, intersection

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.unosat import read_damage_layer

METRIC_CRS = "EPSG:32636"
ROAD_CLASS = "Classification3"
DEBRIS_VALUE = "debris_0725"
FRACTION_TOLERANCE = 1e-9
LENGTH_TOLERANCE_METRES = 1e-6


def _percent(value, denominator):
    return 100.0 * value / denominator if denominator else None


def road_class_lengths(roads):
    """Measure planar XY lengths and group all classifications, including NULL."""
    lengths = roads.to_crs(METRIC_CRS).geometry.length
    table = roads[[ROAD_CLASS]].assign(length_m=lengths)
    total = float(lengths.sum())
    classified = float(lengths.loc[roads[ROAD_CLASS].notna()].sum())
    rows = []
    for code, group in table.groupby(ROAD_CLASS, dropna=False):
        length = float(group.length_m.sum())
        rows.append({
            "classification": None if pd.isna(code) else int(code),
            "feature_count": len(group),
            "length_m": length,
            "length_km": length / 1000,
            "percent_total_length": _percent(length, total),
            "percent_classified_length": None if pd.isna(code) else _percent(length, classified),
        })
    if sum(row["feature_count"] for row in rows) != len(roads) or not np.isclose(
        sum(row["length_m"] for row in rows), total, rtol=1e-12, atol=1e-9
    ):
        raise ValueError("Class totals do not reconcile with the road feature totals")
    return {
        "feature_count": len(roads), "total_length_m": total, "total_length_km": total / 1000,
        "classified_length_m": classified, "classified_length_km": classified / 1000,
        "by_classification": rows,
    }


def road_diagnostics(raw, processed, boundary):
    """Compare clipped road lengths by native OBJECTID and retain null classes."""
    raw, processed = (frame.set_index("OBJECTID") for frame in (raw, processed))
    for frame in (raw, processed):
        if not frame.index.is_unique or frame.index.hasnans:
            raise ValueError("Road diagnostics require unique, non-null OBJECTID values")
    if not processed.index.isin(raw.index).all():
        raise ValueError("Processed roads have OBJECTIDs absent from the raw source")

    from_raw = raw.loc[processed.index]
    left, right = from_raw[ROAD_CLASS], processed[ROAD_CLASS]
    if not (left.eq(right) | (left.isna() & right.isna())).fillna(False).all():
        raise ValueError("Processed roads changed source classifications")
    raw_lengths = raw.to_crs(METRIC_CRS).geometry.length
    processed_lengths = processed.to_crs(METRIC_CRS).geometry.length
    differences = raw_lengths - processed_lengths.reindex(raw.index, fill_value=0)
    excludes = ~raw.index.isin(processed.index)
    retained = differences.loc[processed.index]
    shorter = retained[retained > LENGTH_TOLERANCE_METRES]
    longer = retained[retained < -LENGTH_TOLERANCE_METRES]
    mask = boundary.to_crs(raw.crs).geometry.iloc[0]

    def details(ids):
        return [
            {
                "objectid": int(oid),
                "classification": None if pd.isna(raw.at[oid, ROAD_CLASS]) else int(raw.at[oid, ROAD_CLASS]),
                "raw_length_m": float(raw_lengths.at[oid]),
                "processed_length_m": float(processed_lengths.get(oid, 0.0)),
                "net_length_removed_m": float(differences.at[oid]),
                "raw_intersects_gaza": bool(raw.geometry.at[oid].intersects(mask)),
                "raw_covered_by_gaza": bool(raw.geometry.at[oid].covered_by(mask)),
            }
            for oid in ids
        ]

    excluded_m = float(differences.loc[excludes].sum())
    retained_m = float(retained.sum())
    overall = float(differences.sum())
    if not np.isclose(overall, float(raw_lengths.sum() - processed_lengths.sum()), atol=1e-6, rtol=0):
        raise ValueError("Removed length does not reconcile with source and output lengths")
    return {
        "measurement_crs": METRIC_CRS,
        "raw": road_class_lengths(raw),
        "processed": road_class_lengths(processed),
        "excluded_records": details(raw.index[excludes]),
        "shortened_records": details(shorter.index),
        "lengthened_records": details(longer.index),
        "excluded_length_m": excluded_m,
        "retained_net_length_removed_m": retained_m,
        "total_net_length_removed_m": overall,
    }


def intersection_fractions(original_area, intersection_area):
    """Clamp only dimensionless roundoff around zero or one."""
    original_area = np.asarray(original_area, dtype=float)
    intersection_area = np.asarray(intersection_area, dtype=float)
    if not np.isfinite(original_area).all() or (original_area <= 0).any():
        raise ValueError("Original hexagon areas must be finite and positive")
    fractions = intersection_area / original_area
    if not np.isfinite(fractions).all() or (
        (fractions < -FRACTION_TOLERANCE) | (fractions > 1 + FRACTION_TOLERANCE)
    ).any():
        raise ValueError("Intersection fractions outside [0, 1] beyond numerical tolerance")
    return np.clip(fractions, 0, 1)


def debris_intersections(cells, mask):
    """Compute original centroids and clipped areas without modifying the input cells."""
    if cells.crs is None or cells.crs.to_epsg() != 32636:
        raise ValueError("Expected original UNEP polygons in EPSG:32636")
    inside = intersection(cells.geometry.array, mask)
    fractions = intersection_fractions(cells.geometry.area.to_numpy(), area(inside))
    centers = cells.geometry.centroid
    return cells.assign(
        intersection_geometry=gpd.GeoSeries(inside, index=cells.index, crs=cells.crs),
        area_fraction=fractions,
        center_inside=centers.covered_by(mask),
        crossing=(fractions > 0) & (fractions < 1 - FRACTION_TOLERANCE),
    )


def debris_diagnostics(analyzed, mask):
    """Compare full, centroid, and weighted estimates, preserving unknowns."""
    full = analyzed.area_fraction.gt(0)
    crossing = analyzed.crossing
    values = analyzed[DEBRIS_VALUE]
    weighted = values * analyzed.area_fraction

    def summarize(included, estimates):
        known = estimates.loc[included].dropna()
        return {
            "included": int(included.sum()), "known": len(known),
            "unknown": int(included.sum()) - len(known), "zero": int(known.eq(0).sum()),
            "total_known_tonnes": float(known.sum()),
        }

    methods = {}
    for label, included, estimates in (
        ("A_intersection", full, values),
        ("B_centroid", analyzed.center_inside, values),
        ("C_proportional", full, weighted),
    ):
        row = summarize(included, estimates)
        row["crossing_contribution"] = summarize(included & crossing, estimates)
        methods[label] = row
    baseline = methods["A_intersection"]["total_known_tonnes"]
    for row in methods.values():
        difference = row["total_known_tonnes"] - baseline
        row.update(
            difference_tonnes=difference,
            absolute_difference_tonnes=abs(difference),
            percent_difference=_percent(difference, baseline),
        )
    return {
        "measurement_crs": METRIC_CRS,
        "source_cells": len(analyzed),
        "fraction_tolerance": FRACTION_TOLERANCE,
        "fraction_range": [float(analyzed.area_fraction.min()), float(analyzed.area_fraction.max())],
        "crossing_source": summarize(crossing, values),
        "uncovered_area_km2": mask.difference(analyzed.geometry.union_all()).area / 1e6,
        "methods": methods,
    }


def load_diagnostics(repository_root):
    config = load_configuration(repository_root)
    output = config.python_outputs["vector_path"]
    selection = config.preprocessing["boundary"]
    layer = config.datasets[selection["dataset"]]["layers"][selection["layer"]]
    boundary = gpd.read_file(output, layer=layer["output_layer"])
    if len(boundary) != 1 or boundary.crs is None or not boundary.geometry.is_valid.all():
        raise ValueError("Expected the valid Gaza boundary produced by DE-007")
    dataset = config.datasets["unosat_roads"]
    layer = dataset["layers"]["road_damage"]
    roads = read_damage_layer(dataset["raw_path"], layer["source_layer"])
    processed = gpd.read_file(output, layer=layer["output_layer"])
    dataset = config.datasets["unep"]
    layer = dataset["layers"]["debris"]
    cells = gpd.read_file(dataset["raw_path"], layer=layer["source_layer"], fid_as_index=True)
    metric_boundary = boundary.to_crs(METRIC_CRS)
    mask = metric_boundary.geometry.iloc[0]
    return road_diagnostics(roads, processed, boundary), debris_intersections(cells, mask), metric_boundary


def write_diagnostics(repository_root):
    """Run both diagnostics and write their JSON reports."""
    root = Path(repository_root).resolve()
    roads, analyzed, boundary = load_diagnostics(root)
    directory = root / "data/metadata"
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, report in (
        ("de017-road-lengths", roads),
        ("de017-debris-sensitivity", debris_diagnostics(analyzed, boundary.geometry.iloc[0])),
    ):
        path = directory / f"{name}.json"
        path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        paths.append(path)
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    for path in write_diagnostics(parser.parse_args().repository_root):
        print(path)


if __name__ == "__main__":
    main()
