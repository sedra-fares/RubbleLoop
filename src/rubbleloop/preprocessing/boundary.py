"""Prepare and validate the Gaza Admin 1 boundary."""

import argparse
from pathlib import Path

import geopandas as gpd
from pyproj import CRS, Geod
from shapely import orient_polygons

from rubbleloop.core.config import load_configuration

REFERENCE_AREA_KM2 = 365.0133
AREA_TOLERANCE_KM2 = 0.01


def _validate_boundary(boundary: gpd.GeoDataFrame, expected_crs: str, geometry_type: str) -> float:
    if len(boundary) != 1:
        raise ValueError(f"Expected one Gaza boundary feature, found {len(boundary)}")
    if boundary.crs != CRS.from_user_input(expected_crs):
        raise ValueError(f"Expected boundary CRS {expected_crs}, got {boundary.crs}")

    geometry = boundary.geometry.iloc[0]
    if (
        geometry is None
        or geometry.is_empty
        or geometry.geom_type != geometry_type
        or not geometry.is_valid
    ):
        raise ValueError(f"Expected a non-empty, valid {geometry_type} boundary")

    # Compute ellipsoidal area in WGS 84 without changing the stored geometry.
    geographic = boundary.to_crs("EPSG:4326").geometry.iloc[0]
    area_m2, _ = Geod(ellps="WGS84").geometry_area_perimeter(orient_polygons(geographic))
    area_km2 = abs(area_m2) / 1_000_000
    if abs(area_km2 - REFERENCE_AREA_KM2) > AREA_TOLERANCE_KM2:
        raise ValueError(
            f"Boundary area {area_km2:.6f} km² differs from the historical reference "
            f"{REFERENCE_AREA_KM2:.4f} km² by more than {AREA_TOLERANCE_KM2:g} km²"
        )
    return area_km2


def prepare_gaza_boundary(repository_root: str | Path) -> float:
    """Write the configured boundary layer and return its validated area in km²."""
    configuration = load_configuration(repository_root)
    selection = configuration.preprocessing["boundary"]
    dataset = configuration.datasets[selection["dataset"]]
    layer = dataset["layers"][selection["layer"]]
    source_path = dataset["raw_path"]
    if not source_path.is_file():
        raise FileNotFoundError(f"Missing OCHA Admin 1 source: {source_path}")

    source = gpd.read_file(source_path, layer=layer["source_layer"], engine="pyogrio")
    field = selection["field"]
    if field not in source.columns:
        raise ValueError(f"Boundary source is missing configured field {field!r}")
    boundary = source.loc[source[field].eq(selection["value"])].copy()
    _validate_boundary(boundary, layer["source_crs"], layer["source_geometry"])

    output_path = configuration.python_outputs["vector_path"]
    output_layer = layer["output_layer"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    boundary.to_file(output_path, layer=output_layer, driver="GPKG", engine="pyogrio", index=False)
    saved = gpd.read_file(output_path, layer=output_layer, engine="pyogrio")
    area = _validate_boundary(saved, layer["source_crs"], layer["source_geometry"])
    if saved[field].iloc[0] != selection["value"] or not saved.geometry.iloc[0].equals(
        boundary.geometry.iloc[0]
    ):
        raise ValueError("Saved boundary does not match the selected source feature")
    return area


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    args = parser.parse_args()
    area = prepare_gaza_boundary(args.repository_root)
    print(f"Gaza boundary validated: one feature, area {area:.6f} km²")


if __name__ == "__main__":
    main()
