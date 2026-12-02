"""Extract explicitly tagged OSM residential land use in Gaza."""

import argparse
from pathlib import Path

import geopandas as gpd
from pyproj import CRS

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.osm import COVERAGE_TOLERANCE_DEGREES, compare_reference
from rubbleloop.preprocessing.polygons import clip_polygons

RESIDENTIAL_CLASS = "residential"
AREA_CRS = "EPSG:32636"


def select_residential(landuse: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Keep explicit residential land-use tags without inferring building uses."""
    return landuse.loc[landuse["fclass"].eq(RESIDENTIAL_CLASS)].copy()


def validate_residential(areas: gpd.GeoDataFrame, mask, crs: CRS) -> None:
    if areas.crs != crs:
        raise ValueError(f"Expected residential areas CRS {crs}, got {areas.crs}")
    if areas.empty:
        raise ValueError("No explicitly tagged residential polygons inside the Gaza boundary")
    if not (
        areas.geom_type.eq("MultiPolygon")
        & areas.geometry.is_valid
        & ~areas.geometry.is_empty
    ).all():
        raise ValueError("Expected valid, non-empty residential MultiPolygons")
    if not areas["fclass"].eq(RESIDENTIAL_CLASS).fillna(False).all():
        raise ValueError("Residential output contains another land-use class")
    if not areas.geometry.covered_by(mask.buffer(COVERAGE_TOLERANCE_DEGREES)).all():
        raise ValueError("Residential polygons extend outside the Gaza boundary")


def prepare_residential_areas(repository_root: str | Path) -> dict:
    config = load_configuration(repository_root)
    output = config.python_outputs["vector_path"]
    selection = config.preprocessing["boundary"]
    boundary_layer = config.datasets[selection["dataset"]]["layers"][selection["layer"]]
    boundary = gpd.read_file(output, layer=boundary_layer["output_layer"])
    if len(boundary) != 1 or boundary.crs is None or not (
        boundary.geom_type.isin(["Polygon", "MultiPolygon"])
        & boundary.geometry.is_valid & ~boundary.geometry.is_empty
    ).all():
        raise ValueError("Expected the valid Gaza polygon produced by DE-007")

    osm = config.datasets["osm"]
    layer = osm["layers"]["residential_landuse"]
    crs = CRS.from_user_input(layer["source_crs"])
    boundary = boundary.to_crs(crs)
    mask = boundary.geometry.iloc[0]
    landuse = gpd.read_file(osm["raw_path"], layer=layer["source_layer"], bbox=tuple(mask.bounds))
    if landuse.crs != crs:
        raise ValueError(f"Expected source land-use CRS {crs}, got {landuse.crs}")
    missing = set(layer["source_attributes"]) - set(landuse.columns)
    if missing:
        raise ValueError(f"Source land use lacks configured attributes: {', '.join(sorted(missing))}")
    source = select_residential(landuse)
    source = source.loc[source.geometry.intersects(mask)]
    clipped = clip_polygons(source, boundary)
    validate_residential(clipped, mask, crs)

    clipped.to_file(output, layer=layer["output_layer"], driver="GPKG", index=False)
    saved = gpd.read_file(output, layer=layer["output_layer"])
    validate_residential(saved, mask, crs)
    if compare_reference(saved, clipped, reference_name="Clip") != {
        "Python-only IDs": 0, "Clip-only IDs": 0, "Matching geometries": len(clipped),
        "Matching reference attributes": len(clipped),
    }:
        raise ValueError("Saved residential polygons did not preserve the clipped selection")

    projected = saved.to_crs(AREA_CRS).geometry
    return {
        "Raw residential polygons intersecting Gaza": len(source),
        "Python residential polygons": len(saved),
        "Partially clipped polygons": int((~source.loc[clipped.index].geometry.covered_by(mask)).sum()),
        "Python polygons exactly covered": int(saved.geometry.covered_by(mask).sum()),
        "Summed polygon area (km²)": projected.area.sum() / 1e6,
        "Total residential union area (km²)": projected.union_all().area / 1e6,
        **compare_reference(saved, source, reference_name="Raw"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    for label, value in prepare_residential_areas(parser.parse_args().repository_root).items():
        print(f"{label}: {value}")


if __name__ == "__main__":
    main()
