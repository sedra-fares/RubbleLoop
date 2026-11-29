"""Select UNOSAT building damage sites inside or on the Gaza boundary."""

import argparse
from pathlib import Path

import geopandas as gpd
import numpy as np
from pyogrio import read_info
from pyproj import CRS
from shapely import get_coordinates

from rubbleloop.core.config import load_configuration

DAMAGE_CLASS_FIELD = "Main_Damage_Site_Class_13"
DAMAGE_CRS = CRS.from_epsg(9707)


def _validate_points(points: gpd.GeoDataFrame) -> None:
    if points.crs != DAMAGE_CRS:
        raise ValueError(f"Expected WGS 84 + EGM96 height (EPSG:9707), got {points.crs}")
    if not (
        points.geom_type.eq("Point")
        & points.geometry.is_valid
        & ~points.geometry.is_empty
        & points.geometry.has_z
    ).all() or not np.isfinite(get_coordinates(points.geometry.array, include_z=True)).all():
        raise ValueError("Expected valid, non-empty points with finite XYZ coordinates")


def filter_damage_points(points: gpd.GeoDataFrame, boundary: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Apply an inclusive horizontal boundary test without transforming source points."""
    _validate_points(points)
    if (
        len(boundary) != 1 or boundary.crs is None
        or not boundary.geom_type.isin(["Polygon", "MultiPolygon"]).all()
        or not boundary.geometry.is_valid.all() or boundary.geometry.is_empty.any()
    ):
        raise ValueError("Expected the valid Gaza polygon produced by DE-007")
    horizontal = DAMAGE_CRS.sub_crs_list[0]
    mask = boundary.to_crs(horizontal).geometry.iloc[0]
    return points.loc[points.geometry.covered_by(mask)].copy()


def compare_damage_points(points: gpd.GeoDataFrame, reference: gpd.GeoDataFrame) -> dict[str, int]:
    """Compare records by File Geodatabase OBJECTID, including their Z values."""
    for frame in (points, reference):
        if not frame["OBJECTID"].is_unique or frame["OBJECTID"].isna().any():
            raise ValueError("Comparison requires unique, non-null OBJECTID values")
    points = points.set_index("OBJECTID")
    reference = reference.set_index("OBJECTID")
    ids = points.index.intersection(reference.index)
    left, right = points.loc[ids], reference.loc[ids]
    xyz = get_coordinates(left.geometry.array, include_z=True)
    reference_xyz = get_coordinates(right.geometry.array, include_z=True)
    attrs, ref_attrs = left.drop(columns=left.geometry.name), right.drop(columns=right.geometry.name)
    # Align fields by name and compare nulls explicitly. Storage types can differ.
    common = attrs.columns.intersection(ref_attrs.columns)
    matches = attrs[common].eq(ref_attrs[common]) | (
        attrs[common].isna() & ref_attrs[common].isna()
    )
    return {
        "Output-only IDs": len(points) - len(ids),
        "Reference-only IDs": len(reference) - len(ids),
        "Matching XY": int((xyz[:, :2] == reference_xyz[:, :2]).all(axis=1).sum()),
        "Matching Z": int((xyz[:, 2] == reference_xyz[:, 2]).sum()),
        "Matching shared attributes": int(matches.fillna(False).all(axis=1).sum()),
        "Unshared attribute fields": len(attrs.columns.symmetric_difference(ref_attrs.columns)),
    }


def prepare_unosat_buildings(repository_root: str | Path) -> dict:
    """Filter the configured source, write PointZ, and validate the saved layer."""
    config = load_configuration(repository_root)
    output = config.python_outputs["vector_path"]
    selection = config.preprocessing["boundary"]
    boundary_layer = config.datasets[selection["dataset"]]["layers"][selection["layer"]]
    boundary = gpd.read_file(output, layer=boundary_layer["output_layer"])

    dataset = config.datasets["unosat_buildings"]
    layer = dataset["layers"]["building_damage"]
    # Pyogrio exposes OpenFileGDB's native OBJECTID as the feature index.
    source = gpd.read_file(dataset["raw_path"], layer=layer["source_layer"], fid_as_index=True)
    source = source.rename_axis("OBJECTID").reset_index()
    schema = read_info(dataset["raw_path"], layer=layer["source_layer"])
    # GDAL reads integer fields with nulls as floats by default. Restore their
    # native integer width with pandas nullable integers before writing.
    nullable_integers = {
        name: dtype.capitalize()
        for name, dtype in zip(schema["fields"], schema["dtypes"])
        if dtype in {"int16", "int32", "int64"} and source[name].isna().any()
    }
    source = source.astype(nullable_integers)
    missing = set(layer["source_attributes"]) - set(source.columns)
    if missing:
        raise ValueError(f"Source damage sites lack configured attributes: {', '.join(sorted(missing))}")
    selected = filter_damage_points(source, boundary)
    if selected.empty:
        raise ValueError("No UNOSAT building damage points inside the Gaza boundary")

    reference = layer["qgis_reference"]
    historical = gpd.read_file(reference["path"], layer=reference["layer"])
    _validate_points(historical)
    selected.to_file(output, layer=layer["output_layer"], driver="GPKG", index=False)
    saved = gpd.read_file(output, layer=layer["output_layer"])
    if len(filter_damage_points(saved, boundary)) != len(saved):
        raise ValueError("Saved damage points extend outside the Gaza boundary")
    round_trip = compare_damage_points(saved, selected)
    if round_trip != {
        "Output-only IDs": 0,
        "Reference-only IDs": 0,
        "Matching XY": len(selected),
        "Matching Z": len(selected),
        "Matching shared attributes": len(selected),
        "Unshared attribute fields": 0,
    }:
        raise ValueError(f"Saved damage sites did not preserve the source selection: {round_trip}")

    return {
        "Source sites": len(source),
        "Python sites": len(saved),
        "QGIS sites": len(historical),
        **compare_damage_points(saved, historical),
        "Python damage classes": saved[DAMAGE_CLASS_FIELD].value_counts(dropna=False).to_dict(),
        "QGIS damage classes": historical[DAMAGE_CLASS_FIELD].value_counts(dropna=False).to_dict(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    for label, value in prepare_unosat_buildings(parser.parse_args().repository_root).items():
        print(f"{label}: {value:,}" if isinstance(value, int) else f"{label}: {value}")


if __name__ == "__main__":
    main()
