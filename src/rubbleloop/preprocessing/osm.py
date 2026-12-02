"""Reference comparison shared by OSM preprocessing tasks."""

import geopandas as gpd
from shapely import equals

# Allow sub-millimetre numerical noise when checking clipped geometry.
COVERAGE_TOLERANCE_DEGREES = 1e-9


def compare_reference(
    roads: gpd.GeoDataFrame, reference: gpd.GeoDataFrame, *, reference_name: str = "QGIS"
) -> dict[str, int]:
    """Compare matching OSM IDs without requiring the historical count."""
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
        f"{reference_name}-only IDs": len(reference) - len(shared),
        "Matching geometries": int(equals(road_rows.geometry.array, reference_rows.geometry.array).sum()),
        "Matching reference attributes": int(
            (
                road_rows[attributes.columns].eq(attributes)
                | (road_rows[attributes.columns].isna() & attributes.isna())
            ).fillna(False).all(axis=1).sum()
        ),
    }
