from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.ops import unary_union

from rubbleloop.data_access.spatial import load_vector_layer
from rubbleloop.analysis.debris_clustering import analyze_debris_clustering


PROJECT_ROOT = Path(__file__).resolve().parents[3]

DEBRIS_LAYER = "unep_debris_gaza"
FACILITIES_LAYER = "critical_facility_points_gaza"

ANALYSIS_CRS = "EPSG:32636"
DEFAULT_DISTANCE_M = 1000.0


def _validate_layer(layer, layer_name):
    """Validate a spatial layer before analysis."""

    if not isinstance(layer, gpd.GeoDataFrame):
        raise TypeError(f"{layer_name} must be a GeoDataFrame.")

    if layer.empty:
        raise ValueError(f"{layer_name} is empty.")

    if layer.crs is None:
        raise ValueError(f"{layer_name} has no CRS defined.")

    if layer.geometry.isna().any():
        raise ValueError(f"{layer_name} contains null geometries.")

    if layer.geometry.is_empty.any():
        raise ValueError(f"{layer_name} contains empty geometries.")

    if not layer.geometry.is_valid.all():
        raise ValueError(f"{layer_name} contains invalid geometries.")

    return layer


def analyze_debris_clusters_facilities(
    repository_root: Path = PROJECT_ROOT,
    distance_m: float = DEFAULT_DISTANCE_M,
    eps: float = 250.0,
    min_samples: int = 5,
) -> dict:
    """
    Analyze the proximity between debris clusters
    and critical facilities.

    DBSCAN clusters are generated from the debris layer.
    Each cluster is spatially matched with nearby facilities.

    Args:
        repository_root: Root directory of the project.
        distance_m: Maximum distance for nearby facilities.
        eps: DBSCAN neighborhood distance in meters.
        min_samples: Minimum number of samples for DBSCAN.

    Returns:
        Dictionary containing summary and cluster-facility
        proximity statistics.
    """

    repository_root = Path(repository_root)

    if (
        isinstance(distance_m, bool)
        or not isinstance(distance_m, (int, float))
        or not pd.notna(distance_m)
        or distance_m <= 0
        or distance_m == float("inf")
    ):
        raise ValueError("distance_m must be a positive finite number.")

    # -----------------------------------------------------
    # Load layers
    # -----------------------------------------------------

    debris = load_vector_layer(
        repository_root,
        DEBRIS_LAYER,
    )

    facilities = load_vector_layer(
        repository_root,
        FACILITIES_LAYER,
    )

    # -----------------------------------------------------
    # Validate layers
    # -----------------------------------------------------

    _validate_layer(debris, DEBRIS_LAYER)
    _validate_layer(facilities, FACILITIES_LAYER)

    # -----------------------------------------------------
    # Reproject layers
    # -----------------------------------------------------

    debris = debris.to_crs(ANALYSIS_CRS)
    facilities = facilities.to_crs(ANALYSIS_CRS)

    # -----------------------------------------------------
    # Perform debris clustering
    # -----------------------------------------------------

    clustering_result = analyze_debris_clustering(
        repository_root,
        eps=eps,
        min_samples=min_samples,
    )

    assignments = pd.DataFrame(
        clustering_result["assignments"]
    )

    if assignments.empty:
        return {
            "summary": {
                "total_clusters": 0,
                "total_facilities": len(facilities),
                "clusters_with_nearby_facilities": 0,
                "distance_threshold_m": float(distance_m),
            },
            "cluster_facility_proximity": [],
        }

    required_fields = {"source_id", "cluster_id"}

    if not required_fields.issubset(assignments.columns):
        raise ValueError(
            "Clustering assignments must contain "
            "'source_id' and 'cluster_id'."
        )

    # -----------------------------------------------------
    # Match debris rows with cluster assignments
    # -----------------------------------------------------

    debris = debris.copy()

    debris["_source_id"] = debris.index

    assignments["source_id"] = assignments["source_id"].astype(int)

    debris_with_clusters = debris.merge(
        assignments[["source_id", "cluster_id"]],
        left_on="_source_id",
        right_on="source_id",
        how="inner",
    )

    # Exclude DBSCAN noise
    debris_with_clusters = debris_with_clusters[
        debris_with_clusters["cluster_id"] != -1
    ].copy()

    # -----------------------------------------------------
    # Cluster geometry and facility proximity
    # -----------------------------------------------------

    cluster_results = []

    for cluster_id, cluster_debris in debris_with_clusters.groupby(
        "cluster_id"
    ):

        cluster_geometry = unary_union(
            cluster_debris.geometry.tolist()
        )

        facility_distances = facilities.geometry.distance(
            cluster_geometry
        )

        nearby_facilities = facilities[
            facility_distances <= distance_m
        ].copy()

        nearby_facilities["distance_to_cluster_m"] = (
            facility_distances[
                facility_distances <= distance_m
            ].round(2)
        )

        nearest_distance = (
            float(facility_distances.min())
            if not facility_distances.empty
            else None
        )

        nearest_facility = None

        if not facilities.empty:
            nearest_index = facility_distances.idxmin()
            nearest_record = facilities.loc[nearest_index]

            nearest_facility = {
                "name": nearest_record.get("name"),
                "facility_type": nearest_record.get(
                    "facility_type"
                ),
                "facility_category": nearest_record.get(
                    "facility_category"
                ),
                "distance_m": round(nearest_distance, 2),
            }

        facility_records = []

        for index, facility in nearby_facilities.iterrows():
            facility_records.append(
                {
                    "name": facility.get("name"),
                    "facility_type": facility.get(
                        "facility_type"
                    ),
                    "facility_category": facility.get(
                        "facility_category"
                    ),
                    "distance_m": round(
                        float(
                            facility["distance_to_cluster_m"]
                        ),
                        2,
                    ),
                }
            )

        cluster_results.append(
            {
                "cluster_id": int(cluster_id),
                "debris_cell_count": len(cluster_debris),
                "nearby_facilities_count": len(
                    nearby_facilities
                ),
                "nearest_facility_distance_m": (
                    round(nearest_distance, 2)
                    if nearest_distance is not None
                    else None
                ),
                "nearest_facility": nearest_facility,
                "nearby_facilities": facility_records,
                "has_nearby_facilities": (
                    len(nearby_facilities) > 0
                ),
            }
        )

    # -----------------------------------------------------
    # Summary
    # -----------------------------------------------------

    clusters_with_facilities = sum(
        result["has_nearby_facilities"]
        for result in cluster_results
    )

    summary = {
        "total_clusters": len(cluster_results),
        "total_facilities": len(facilities),
        "clusters_with_nearby_facilities": int(
            clusters_with_facilities
        ),
        "clusters_without_nearby_facilities": (
            len(cluster_results)
            - clusters_with_facilities
        ),
        "distance_threshold_m": float(distance_m),
        "analysis_crs": ANALYSIS_CRS,
    }

    return {
        "summary": summary,
        "cluster_facility_proximity": cluster_results,
    }