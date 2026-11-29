"""Clip UNEP cells to Gaza while retaining their original debris estimates."""

import argparse
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import geopandas as gpd
from pyproj import CRS
from shapely import equals

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.polygons import clip_polygons

DEBRIS_FIELD = "debris_0725"
COVERAGE_TOLERANCE_METRES = 1e-4


def read_debris_reference(path: Path, layer: str) -> gpd.GeoDataFrame:
    """Read an exact temporary copy because GDAL strips the literal newline."""
    if "\n" not in path.name:
        return gpd.read_file(path, layer=layer, fid_as_index=True)
    with TemporaryDirectory() as directory:
        copy = Path(directory) / "reference.gpkg"
        copyfile(path, copy)
        return gpd.read_file(copy, layer=layer, fid_as_index=True)


def estimate_stats(cells: gpd.GeoDataFrame) -> dict:
    values = cells[DEBRIS_FIELD]
    known = values.dropna()
    return {
        "cells": len(cells),
        "known": len(known),
        "missing": int(values.isna().sum()),
        "zero": int(known.eq(0).sum()),
        "minimum_tonnes": float(known.min()) if len(known) else None,
        "maximum_tonnes": float(known.max()) if len(known) else None,
        "total_known_tonnes": float(known.sum()) if len(known) else None,
    }


def validate_cells(cells: gpd.GeoDataFrame, mask, expected_crs: CRS) -> None:
    if cells.crs != expected_crs:
        raise ValueError(f"Expected debris CRS {expected_crs}, got {cells.crs}")
    if cells.empty or not (
        cells.geom_type.eq("MultiPolygon") & cells.geometry.is_valid & ~cells.geometry.is_empty
    ).all():
        raise ValueError("Expected non-empty, valid MultiPolygon debris cells")
    if not cells.geometry.covered_by(mask.buffer(COVERAGE_TOLERANCE_METRES)).all():
        raise ValueError("Clipped debris cells extend outside the Gaza boundary")


def compare_cells(cells: gpd.GeoDataFrame, reference: gpd.GeoDataFrame) -> dict[str, int]:
    """Compare cells by native GeoPackage FID, preserving distinctions such as null and zero."""
    if cells.crs != reference.crs or not cells.index.is_unique or not reference.index.is_unique:
        raise ValueError("Cell comparison requires matching CRS and unique feature IDs")
    shared = cells.index.intersection(reference.index)
    left, right = cells.loc[shared], reference.loc[shared]
    attrs = left.drop(columns=left.geometry.name)
    ref_attrs = right.drop(columns=right.geometry.name)
    fields = attrs.columns.intersection(ref_attrs.columns)
    matches = attrs[fields].eq(ref_attrs[fields]) | (attrs[fields].isna() & ref_attrs[fields].isna())
    return {
        "output_only_ids": len(cells) - len(shared),
        "reference_only_ids": len(reference) - len(shared),
        "matching_geometries": int(equals(left.geometry.array, right.geometry.array).sum()),
        "matching_shared_attributes": int(matches.fillna(False).all(axis=1).sum()),
        "unshared_fields": len(attrs.columns.symmetric_difference(ref_attrs.columns)),
    }


def prepare_unep_debris(repository_root: str | Path) -> dict:
    config = load_configuration(repository_root)
    output = config.python_outputs["vector_path"]
    selection = config.preprocessing["boundary"]
    boundary_layer = config.datasets[selection["dataset"]]["layers"][selection["layer"]]
    dataset = config.datasets["unep"]
    layer = dataset["layers"]["debris"]
    expected_crs = CRS.from_user_input(layer["source_crs"])
    boundary = gpd.read_file(output, layer=boundary_layer["output_layer"])
    if (
        len(boundary) != 1 or boundary.crs is None
        or not boundary.geom_type.isin(["Polygon", "MultiPolygon"]).all()
        or not boundary.geometry.is_valid.all() or boundary.geometry.is_empty.any()
    ):
        raise ValueError("Expected the valid Gaza polygon produced by DE-007")
    boundary = boundary.to_crs(expected_crs)
    mask = boundary.geometry.iloc[0]

    source = gpd.read_file(dataset["raw_path"], layer=layer["source_layer"], fid_as_index=True)
    if source.crs != expected_crs:
        raise ValueError(f"Expected source debris CRS {expected_crs}, got {source.crs}")
    if not (source.geom_type.eq(layer["source_geometry"]) & source.geometry.is_valid).all():
        raise ValueError("Invalid or unexpected source debris geometry")
    missing = set(layer["source_attributes"]) - set(source.columns)
    if missing:
        raise ValueError(f"Source debris cells lack configured fields: {', '.join(sorted(missing))}")

    reference = layer["qgis_reference"]
    historical = read_debris_reference(reference["path"], reference["layer"])
    clipped = clip_polygons(source, boundary)
    validate_cells(clipped, mask, expected_crs)
    # Write the named fid index as the GeoPackage's native feature identifier.
    clipped.to_file(output, layer=layer["output_layer"], driver="GPKG", index=True)
    saved = gpd.read_file(output, layer=layer["output_layer"], fid_as_index=True)
    validate_cells(saved, mask, expected_crs)
    if compare_cells(saved, clipped) != {
        "output_only_ids": 0,
        "reference_only_ids": 0,
        "matching_geometries": len(clipped),
        "matching_shared_attributes": len(clipped),
        "unshared_fields": 0,
    }:
        raise ValueError("The saved debris layer did not preserve the clipped selection")
    gaps_area = mask.difference(saved.geometry.union_all()).area
    return {
        "Source estimates": estimate_stats(source),
        "Python estimates": estimate_stats(saved),
        "QGIS estimates": estimate_stats(historical),
        "Partially clipped cells": int((~source.loc[saved.index].geometry.covered_by(mask)).sum()),
        "Excluded cells": len(source) - len(saved),
        "Python cells covered without tolerance": int(saved.geometry.covered_by(mask).sum()),
        "Area without cell coverage (km²)": gaps_area / 1e6,
        "Area without cell coverage (%)": 100 * gaps_area / mask.area,
        **compare_cells(saved, historical),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    for label, value in prepare_unep_debris(parser.parse_args().repository_root).items():
        print(f"{label}: {value}")


if __name__ == "__main__":
    main()
