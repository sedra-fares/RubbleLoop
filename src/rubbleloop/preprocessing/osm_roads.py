"""Clip regional OpenStreetMap roads to the prepared Gaza boundary."""

import argparse
from pathlib import Path

import geopandas as gpd
from pyproj import CRS
from shapely import equals
from shapely.geometry import MultiLineString

from rubbleloop.core.config import load_configuration

# Allow sub-millimetre numerical noise when checking clipped endpoints.
COVERAGE_TOLERANCE_DEGREES = 1e-9


def _line_parts(geometry):
    if geometry.geom_type == "LineString":
        yield geometry
    elif geometry.geom_type in {"MultiLineString", "GeometryCollection"}:
        for part in geometry.geoms:
            yield from _line_parts(part)


def clip_roads(roads: gpd.GeoDataFrame, boundary: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Keep each source feature's linework and attributes, excluding point-only touches."""
    clipped = gpd.clip(roads, boundary, sort=True)
    clipped.geometry = clipped.geometry.map(lambda geom: MultiLineString(list(_line_parts(geom))))
    return clipped.loc[~clipped.geometry.is_empty].copy()


def validate_roads(roads: gpd.GeoDataFrame, boundary, expected_crs: CRS) -> None:
    if roads.crs != expected_crs:
        raise ValueError(f"Expected roads CRS {expected_crs}, got {roads.crs}")
    if roads.empty or not (
        roads.geom_type.isin(["LineString", "MultiLineString"])
        & roads.geometry.is_valid
        & ~roads.geometry.is_empty
    ).all():
        raise ValueError("Expected non-empty, valid line geometries in the roads layer")
    if not roads.geometry.covered_by(boundary.buffer(COVERAGE_TOLERANCE_DEGREES)).all():
        raise ValueError("Clipped roads extend outside the Gaza boundary")


def compare_reference(roads: gpd.GeoDataFrame, reference: gpd.GeoDataFrame) -> dict[str, int]:
    """Compare matching road IDs without requiring the historical count."""
    for frame in (roads, reference):
        if frame["osm_id"].isna().any() or not frame["osm_id"].is_unique:
            raise ValueError("Reference comparison requires unique, non-null OSM IDs")
    roads = roads.set_index("osm_id")
    reference = reference.to_crs(roads.crs).set_index("osm_id")
    shared = roads.index.intersection(reference.index)
    road_rows, reference_rows = roads.loc[shared], reference.loc[shared]
    attributes = reference_rows.drop(columns=reference_rows.geometry.name)
    return {
        "Python-only IDs": len(roads) - len(shared),
        "QGIS-only IDs": len(reference) - len(shared),
        "Matching geometries": int(equals(road_rows.geometry.array, reference_rows.geometry.array).sum()),
        "Matching reference attributes": int(
            (
                road_rows[attributes.columns].eq(attributes)
                | (road_rows[attributes.columns].isna() & attributes.isna())
            ).fillna(False).all(axis=1).sum()
        ),
    }


def prepare_osm_roads(repository_root: str | Path) -> dict[str, int]:
    """Write and reopen the configured OSM roads layer, preserving sibling layers."""
    config = load_configuration(repository_root)
    dataset = config.datasets["osm"]
    layer = dataset["layers"]["roads"]
    selection = config.preprocessing["boundary"]
    boundary_layer = config.datasets[selection["dataset"]]["layers"][selection["layer"]]
    output = config.python_outputs["vector_path"]
    expected_crs = CRS.from_user_input(layer["source_crs"])

    boundary = gpd.read_file(output, layer=boundary_layer["output_layer"])
    if len(boundary) != 1 or boundary.crs is None or not boundary.geometry.is_valid.all():
        raise ValueError("Expected the valid Gaza boundary produced by DE-007")
    boundary = boundary.to_crs(expected_crs)
    roads = gpd.read_file(dataset["raw_path"], layer=layer["source_layer"])
    if roads.crs != expected_crs:
        raise ValueError(f"Expected source roads CRS {expected_crs}, got {roads.crs}")
    missing = set(layer["source_attributes"]) - set(roads.columns)
    if missing:
        raise ValueError(f"Source roads lack configured attributes: {', '.join(sorted(missing))}")

    reference = layer["qgis_reference"]
    historical = gpd.read_file(reference["path"], layer=reference["layer"])
    clipped = clip_roads(roads, boundary)
    validate_roads(clipped, boundary.geometry.iloc[0], expected_crs)
    clipped.to_file(output, layer=layer["output_layer"], driver="GPKG", index=False)
    saved = gpd.read_file(output, layer=layer["output_layer"])
    validate_roads(saved, boundary.geometry.iloc[0], expected_crs)
    if len(saved) != len(clipped):
        raise ValueError(f"Saved {len(saved)} roads, expected {len(clipped)}")

    return {
        "Source roads": len(roads),
        "Python roads": len(saved),
        "QGIS roads": len(historical),
        "Python roads covered without tolerance": int(
            saved.geometry.covered_by(boundary.geometry.iloc[0]).sum()
        ),
        **compare_reference(saved, historical),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    for label, count in prepare_osm_roads(parser.parse_args().repository_root).items():
        print(f"{label}: {count:,}")


if __name__ == "__main__":
    main()
