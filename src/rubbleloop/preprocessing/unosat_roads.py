"""Clip UNOSAT road damage linework without transforming source Z values."""

import argparse
from pathlib import Path

import geopandas as gpd
import numpy as np
from pyproj import CRS
from shapely import equals, get_coordinates, normalize, to_wkb

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.osm_roads import clip_roads
from rubbleloop.preprocessing.unosat import read_damage_layer

DAMAGE_CLASS_FIELD = "Classification3"
COVERAGE_TOLERANCE_METRES = 1e-4


def validate_roads(roads: gpd.GeoDataFrame, mask, expected_crs: CRS) -> None:
    if roads.crs != expected_crs:
        raise ValueError(f"Expected roads CRS {expected_crs}, got {roads.crs}")
    if roads.empty or not (
        roads.geom_type.eq("MultiLineString")
        & roads.geometry.is_valid
        & ~roads.geometry.is_empty
        & roads.geometry.has_z
    ).all() or not np.isfinite(get_coordinates(roads.geometry.array, include_z=True)).all():
        raise ValueError("Expected valid, non-empty MultiLineString Z geometries with finite XYZ")
    if not roads.geometry.covered_by(mask.buffer(COVERAGE_TOLERANCE_METRES)).all():
        raise ValueError("Clipped roads extend outside the Gaza boundary")


def compare_roads(roads: gpd.GeoDataFrame, reference: gpd.GeoDataFrame) -> dict[str, int]:
    """Align native IDs and compare topology, normalized XYZ, and source fields."""
    for frame in (roads, reference):
        if frame["OBJECTID"].isna().any() or not frame["OBJECTID"].is_unique:
            raise ValueError("Reference comparison requires unique, non-null OBJECTID values")
    if roads.crs != reference.crs:
        raise ValueError("Roads CRS must agree with the reference CRS")
    roads, reference = roads.set_index("OBJECTID"), reference.set_index("OBJECTID")
    shared = roads.index.intersection(reference.index)
    left, right = roads.loc[shared], reference.loc[shared]
    left_xyz = to_wkb(normalize(left.geometry.array), output_dimension=3)
    right_xyz = to_wkb(normalize(right.geometry.array), output_dimension=3)
    attrs = left.drop(columns=left.geometry.name)
    ref_attrs = right.drop(columns=right.geometry.name)
    fields = attrs.columns.intersection(ref_attrs.columns)
    matches = attrs[fields].eq(ref_attrs[fields]) | (attrs[fields].isna() & ref_attrs[fields].isna())
    return {
        "Output-only IDs": len(roads) - len(shared),
        "Reference-only IDs": len(reference) - len(shared),
        "Matching XY topology": int(equals(left.geometry.array, right.geometry.array).sum()),
        "Matching normalized XYZ": int((left_xyz == right_xyz).sum()),
        "Matching shared attributes": int(matches.fillna(False).all(axis=1).sum()),
        "Unshared attribute fields": len(attrs.columns.symmetric_difference(ref_attrs.columns)),
    }


def prepare_unosat_roads(repository_root: str | Path) -> dict:
    """Write and reopen the configured road damage layer, preserving sibling layers."""
    config = load_configuration(repository_root)
    output = config.python_outputs["vector_path"]
    selection = config.preprocessing["boundary"]
    boundary_layer = config.datasets[selection["dataset"]]["layers"][selection["layer"]]
    dataset = config.datasets["unosat_roads"]
    layer = dataset["layers"]["road_damage"]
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

    source = read_damage_layer(dataset["raw_path"], layer["source_layer"])
    if source.crs != expected_crs:
        raise ValueError(f"Expected source roads CRS {expected_crs}, got {source.crs}")
    missing = set(layer["source_attributes"]) - set(source.columns)
    if missing:
        raise ValueError(f"Source roads lack configured attributes: {', '.join(sorted(missing))}")
    reference = layer["qgis_reference"]
    historical = gpd.read_file(reference["path"], layer=reference["layer"])
    clipped = clip_roads(source, boundary)
    validate_roads(clipped, mask, expected_crs)
    clipped.to_file(output, layer=layer["output_layer"], driver="GPKG", index=False)
    saved = gpd.read_file(output, layer=layer["output_layer"])
    validate_roads(saved, mask, expected_crs)
    if compare_roads(saved, clipped) != {
        "Output-only IDs": 0,
        "Reference-only IDs": 0,
        "Matching XY topology": len(clipped),
        "Matching normalized XYZ": len(clipped),
        "Matching shared attributes": len(clipped),
        "Unshared attribute fields": 0,
    }:
        raise ValueError("The saved road damage layer did not preserve the clipped selection")

    return {
        "Source roads": len(source),
        "Python roads": len(saved),
        "QGIS roads": len(historical),
        "Python roads covered without tolerance": int(saved.geometry.covered_by(mask).sum()),
        "Classified Python roads": int(saved[DAMAGE_CLASS_FIELD].notna().sum()),
        "Missing Python classifications": int(saved[DAMAGE_CLASS_FIELD].isna().sum()),
        **compare_roads(saved, historical),
        "Python damage classes": saved[DAMAGE_CLASS_FIELD].value_counts(dropna=False).to_dict(),
        "QGIS damage classes": historical[DAMAGE_CLASS_FIELD].value_counts(dropna=False).to_dict(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    for label, value in prepare_unosat_roads(parser.parse_args().repository_root).items():
        print(f"{label}: {value:,}" if isinstance(value, int) else f"{label}: {value}")


if __name__ == "__main__":
    main()
