from pathlib import Path

import geopandas as gpd
import pandas as pd

from rubbleloop.analysis.priority_scoring import analyze_priority_scoring
from rubbleloop.data_access.spatial import load_vector_layer

from rubbleloop.data_access.supplementary import (
    load_neighborhoods,
    load_localities,
    load_neighborhood_locality_relationships,
    load_pcbs_population,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

RESIDENTIAL_LAYER = "residential_areas_gaza"



def analyze_locality_priority_comparison(
    repository_root: Path = PROJECT_ROOT,
    population_year: int = 2026,
) -> dict:
    """
    Compare residential-area priority scores at locality level.

    Residential areas are assigned to the neighborhood with the
    largest spatial overlap, then mapped to their dominant locality.
    """

    repository_root = Path(repository_root)

        # Load spatial data using shared data-access functions
    residential = load_vector_layer(
        repository_root,
        RESIDENTIAL_LAYER,
    )

    neighborhoods = load_neighborhoods(repository_root)

    localities = load_localities(repository_root)

    intersections = load_neighborhood_locality_relationships(
        repository_root
    )

    population = load_pcbs_population(
        repository_root,
        year=population_year,
    )
    # Normalize identifier types
    residential["osm_id"] = residential["osm_id"].astype(str)
    neighborhoods["neighborhood_code"] = (
        neighborhoods["neighborhood_code"].astype(str)
    )
    localities["locality_code"] = localities["locality_code"].astype(str)

    intersections["neighborhood_code"] = (
        intersections["neighborhood_code"].astype(str)
    )
    intersections["locality_code"] = intersections["locality_code"].astype(str)

    population["locality_code"] = population["locality_code"].astype(str)

    # Keep dominant neighborhood-to-locality relationships
    dominant = intersections[
        intersections["is_dominant"].astype(str).str.lower().isin(
            ["true", "1"]
        )
    ][["neighborhood_code", "locality_code"]].copy()

    # Reproject to a metric CRS for area calculations
    metric_crs = "EPSG:32636"

    residential_metric = residential.to_crs(metric_crs)
    neighborhoods_metric = neighborhoods.to_crs(metric_crs)

    # Spatial join
    joined = gpd.sjoin(
        residential_metric,
        neighborhoods_metric[
            ["neighborhood_code", "geometry"]
        ],
        how="left",
        predicate="intersects",
    )

    # Calculate overlap areas
    overlap_areas = []

    for residential_index, neighborhood_index in zip(
        joined.index,
        joined["index_right"],
    ):
        if pd.isna(neighborhood_index):
            overlap_areas.append(0.0)
        else:
            residential_geometry = residential_metric.loc[
                residential_index, "geometry"
            ]
            neighborhood_geometry = neighborhoods_metric.loc[
                neighborhood_index, "geometry"
            ]

            overlap_areas.append(
                residential_geometry.intersection(
                    neighborhood_geometry
                ).area
            )

    joined["overlap_m2"] = overlap_areas

    joined["residential_area_m2"] = [
        residential_metric.loc[index, "geometry"].area
        for index in joined.index
    ]

    joined["overlap_pct"] = (
        joined["overlap_m2"]
        / joined["residential_area_m2"].replace(0, pd.NA)
        * 100
    )

        # Assign only residential areas with positive spatial overlap
    best_match = (
        joined.loc[joined["overlap_m2"] > 0]
        .sort_values(
            ["overlap_m2", "neighborhood_code"],
            ascending=[False, True],
        )
        .drop_duplicates("osm_id")
        .copy()
    )

    # Map neighborhoods to localities
    mapped = best_match.merge(
        dominant,
        on="neighborhood_code",
        how="left",
    )

    # Get priority scores
    priority_results = analyze_priority_scoring(
        repository_root=repository_root
    )

    scores = pd.DataFrame(
        priority_results["priority_by_residential_area"]
    )

    scores["osm_id"] = scores["osm_id"].astype(str)

    mapped = mapped.merge(
        scores,
        on="osm_id",
        how="left",
    )

    # Add locality names
    mapped = mapped.merge(
        localities[[
            "locality_code",
            "NAMEEN",
            "NAMEAR",
            "governorate_code",
        ]],
        on="locality_code",
        how="left",
    )

    # Population data for selected year
    population_year_data = population[
        population["year"] == population_year
    ].copy()

    population_year_data = population_year_data.drop_duplicates(
        "locality_code"
    )


    # Aggregate residential priority scores by locality
    comparison = mapped.groupby(
        [
            "locality_code",
            "NAMEEN",
            "NAMEAR",
            "governorate_code",
        ],
        dropna=False,
    ).agg(
        residential_area_count=("osm_id", "nunique"),
        mean_priority_score=("priority_score", "mean"),
        max_priority_score=("priority_score", "max"),
        highest_priority_rank=("priority_rank", "min"),
        mean_overlap_pct=("overlap_pct", "mean"),

    ).reset_index()

    # Include all localities, including those without residential areas
    all_localities = localities[[
        "locality_code",
        "NAMEEN",
        "NAMEAR",
        "governorate_code",
    ]].drop_duplicates("locality_code")

    comparison = all_localities.merge(
        comparison,
        on=[
            "locality_code",
            "NAMEEN",
            "NAMEAR",
            "governorate_code",
        ],
        how="left",
    )

    comparison["residential_area_count"] = (
        comparison["residential_area_count"].fillna(0).astype(int)
    )
        # Attach population independently of residential coverage
    comparison = comparison.merge(
        population_year_data[[
            "locality_code",
            "population",
            "data_type",
        ]],
        on="locality_code",
        how="left",
        validate="one_to_one",
    )

    comparison = comparison.sort_values(
        "mean_priority_score",
        ascending=False,
        na_position="last",
    )

    return {
        "summary": {
            "total_localities": len(comparison),
            "localities_with_residential_areas": int(
                (comparison["residential_area_count"] > 0).sum()
            ),
                        "total_residential_areas": int(
                residential["osm_id"].nunique()
            ),
            "mapped_residential_areas": int(
                comparison["residential_area_count"].sum()
            ),
            "unmapped_residential_areas": int(
                residential["osm_id"].nunique()
                - comparison["residential_area_count"].sum()
            ),
            "population_year": population_year,
            "mapping_method": "Largest Area Overlap",
        },
        "locality_priority_comparison": comparison.to_dict(
            orient="records"
        ),
    }
