"""Clip regional OpenStreetMap building footprints to Gaza."""

import argparse
from pathlib import Path

import geopandas as gpd
from pyogrio import read_info
from pyproj import CRS
from shapely.geometry import MultiPolygon

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.osm import COVERAGE_TOLERANCE_DEGREES, compare_reference


def _polygon_parts(geometry):
    if geometry.geom_type == "Polygon" and not geometry.is_empty:
        yield geometry
    elif geometry.geom_type in {"MultiPolygon", "GeometryCollection"}:
        for part in geometry.geoms:
            yield from _polygon_parts(part)


def clip_buildings(buildings: gpd.GeoDataFrame, boundary: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Keep polygonal intersections and preserve each footprint's source attributes."""
    clipped = gpd.clip(buildings, boundary, sort=True)
    clipped.geometry = clipped.geometry.map(lambda geom: MultiPolygon(list(_polygon_parts(geom))))
    return clipped.loc[~clipped.geometry.is_empty].copy()


def validate_buildings(buildings: gpd.GeoDataFrame, boundary, expected_crs: CRS) -> None:
    if buildings.crs != expected_crs:
        raise ValueError(f"Expected buildings CRS {expected_crs}, got {buildings.crs}")
    if buildings.empty or not (
        buildings.geom_type.eq("MultiPolygon")
        & buildings.geometry.is_valid
        & ~buildings.geometry.is_empty
    ).all():
        raise ValueError("Expected non-empty, valid MultiPolygon building footprints")
    if not buildings.geometry.covered_by(boundary.buffer(COVERAGE_TOLERANCE_DEGREES)).all():
        raise ValueError("Clipped buildings extend outside the Gaza boundary")


def prepare_osm_buildings(repository_root: str | Path) -> dict[str, int]:
    """Write and reopen the configured building layer without replacing sibling layers."""
    config = load_configuration(repository_root)
    dataset = config.datasets["osm"]
    layer = dataset["layers"]["buildings"]
    selection = config.preprocessing["boundary"]
    boundary_layer = config.datasets[selection["dataset"]]["layers"][selection["layer"]]
    output = config.python_outputs["vector_path"]
    expected_crs = CRS.from_user_input(layer["source_crs"])

    boundary = gpd.read_file(output, layer=boundary_layer["output_layer"])
    if len(boundary) != 1 or boundary.crs is None or not boundary.geometry.is_valid.all():
        raise ValueError("Expected the valid Gaza boundary produced by DE-007")
    boundary = boundary.to_crs(expected_crs)
    source_count = read_info(dataset["raw_path"], layer=layer["source_layer"])["features"]
    buildings = gpd.read_file(
        dataset["raw_path"], layer=layer["source_layer"], bbox=tuple(boundary.total_bounds)
    )
    if buildings.crs != expected_crs:
        raise ValueError(f"Expected source buildings CRS {expected_crs}, got {buildings.crs}")
    missing = set(layer["source_attributes"]) - set(buildings.columns)
    if missing:
        raise ValueError(f"Source buildings lack configured attributes: {', '.join(sorted(missing))}")

    reference = layer["qgis_reference"]
    historical = gpd.read_file(reference["path"], layer=reference["layer"])
    clipped = clip_buildings(buildings, boundary)
    mask = boundary.geometry.iloc[0]
    validate_buildings(clipped, mask, expected_crs)
    clipped.to_file(output, layer=layer["output_layer"], driver="GPKG", index=False)
    saved = gpd.read_file(output, layer=layer["output_layer"])
    validate_buildings(saved, mask, expected_crs)
    if len(saved) != len(clipped):
        raise ValueError(f"Saved {len(saved)} buildings, expected {len(clipped)}")

    return {
        "Source buildings": source_count,
        "Python buildings": len(saved),
        "QGIS buildings": len(historical),
        "Python buildings covered without tolerance": int(saved.geometry.covered_by(mask).sum()),
        **compare_reference(saved, historical),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    for label, count in prepare_osm_buildings(parser.parse_args().repository_root).items():
        print(f"{label}: {count:,}")


if __name__ == "__main__":
    main()
