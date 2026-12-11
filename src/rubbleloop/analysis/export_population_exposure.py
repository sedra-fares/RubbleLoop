
"""Export residential population exposure results to GeoJSON."""

from pathlib import Path

import geopandas as gpd
import pandas as pd

from rubbleloop.analysis.population_exposure import (
    RESIDENTIAL_LAYER,
    analyze_population_exposure,
)
from rubbleloop.data_access.spatial import load_vector_layer


def export_population_exposure(repository_root: Path) -> Path:
    """Export residential zones with population estimates to GeoJSON."""
    repository_root = Path(repository_root)

    zones = load_vector_layer(
        repository_root,
        RESIDENTIAL_LAYER,
        columns=["osm_id", "fclass", "name"],
    )

    result = analyze_population_exposure(repository_root)
    population_by_zone = result["population_by_residential_area"]

    population_df = pd.DataFrame(population_by_zone)

    if zones["osm_id"].duplicated().any():
        raise ValueError("Residential zones contain duplicate osm_id values.")

    if population_df["osm_id"].duplicated().any():
        raise ValueError("Population results contain duplicate osm_id values.")

    merged = zones.merge(
        population_df,
        on="osm_id",
        how="left",
        validate="one_to_one",
    )

    if merged["estimated_population"].isna().any():
        raise ValueError(
            "Some residential zones are missing population estimates."
        )

    population_gdf = gpd.GeoDataFrame(
        merged,
        geometry="geometry",
        crs=zones.crs,
    )

    output_path = (
        repository_root
        / "data"
        / "processed"
        / "residential_population_exposure.geojson"
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    population_gdf.to_file(output_path, driver="GeoJSON")

    return output_path


if __name__ == "__main__":
    output = export_population_exposure(Path.cwd())
    print(f"Exported population exposure layer to: {output}")
