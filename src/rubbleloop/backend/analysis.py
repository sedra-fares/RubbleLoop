"""Read-only spatial analysis APIs for RubbleLoop."""

import geopandas as gpd
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from shapely.ops import unary_union

from rubbleloop.analysis.building_damage_distribution import analyze_building_damage_distribution
from rubbleloop.analysis.debris_clustering import analyze_debris_clustering
from rubbleloop.analysis.debris_distribution import analyze_debris_distribution
from rubbleloop.analysis.population_exposure import analyze_population_exposure
from rubbleloop.analysis.population_near_debris import analyze_population_near_debris
from rubbleloop.analysis.priority_scoring import analyze_priority_scoring
from rubbleloop.analysis.residential_exposure import analyze_residential_exposure
from rubbleloop.data_access.spatial import load_vector_layer
from rubbleloop.backend.serialization import (
    json_safe,
    serialize_feature_collection,
)

from rubbleloop.analysis.road_proximity_damage import (
    analyze_road_proximity_damage,
    load_road_and_building_layers,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/analysis",
    tags=["Spatial Analysis"],
    responses={
        500: {"description": "Spatial analysis processing error"},
        503: {"description": "Required analysis dataset unavailable"},
    },
)


def _json_safe(value):
    """Compatibility wrapper for shared JSON serialization."""
    return json_safe(value)


def _run_analysis(function, **kwargs) -> dict[str, Any]:
    """Execute an existing spatial analysis function."""

    try:
        return _json_safe(function(PROJECT_ROOT, **kwargs))

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Required analysis dataset is unavailable.",
        ) from exc

    except HTTPException:
        raise        

    except Exception as exc:
        logger.exception(
            "Spatial analysis failed: %s",
            function.__name__,
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to perform spatial analysis.",
        ) from exc


@router.get("/debris")
def get_debris_statistics() -> dict[str, Any]:
    """Return descriptive debris statistics for the configured dataset."""

    return _run_analysis(analyze_debris_distribution)


@router.get("/building-damage")
def get_building_damage_statistics() -> dict[str, Any]:
    """Return building damage classes and administrative distributions."""

    return _run_analysis(analyze_building_damage_distribution)

@router.get("/buildings/geojson")
def get_buildings_geojson() -> dict[str, Any]:
    """Return building damage attributes with their spatial geometries."""

    try:
        buildings = load_vector_layer(
            PROJECT_ROOT,
            "unosat_buildings_gaza",
            columns=[
                "OBJECTID",
                "SiteID",
                "Main_Damage_Site_Class_13",
                "Governorate",
                "Municipality",
            ],
        )

        if buildings.empty:
            raise ValueError("Building layer is empty.")

        if buildings["OBJECTID"].isna().any():
            raise ValueError("Missing building OBJECTID values.")

        if buildings["OBJECTID"].duplicated().any():
            raise ValueError("Duplicate building OBJECTID values.")

        buildings.geometry = buildings.geometry.force_2d()
        buildings = buildings.to_crs("EPSG:4326")

        geojson = json.loads(
            buildings.to_json(na="null", drop_id=False)
        )

        return {
            "type": "FeatureCollection",
            "features": geojson["features"],
            "layer_name": "building_damage",
            "feature_count": len(geojson["features"]),
            "truncated": False,
        }

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Required spatial dataset is unavailable.",
        ) from exc

    except Exception as exc:
        logger.exception("Failed to generate buildings GeoJSON")

        raise HTTPException(
            status_code=500,
            detail="Unable to generate buildings GeoJSON.",
        ) from exc

@router.get("/roads/geojson")
def get_roads_geojson(
    distance_m: float = Query(
        default=100.0,
        gt=0,
        allow_inf_nan=False,
    ),
) -> dict[str, Any]:
    """Return road damage and nearby building counts with geometries."""

    try:
        roads, buildings = load_road_and_building_layers(PROJECT_ROOT)

        road_analysis = analyze_road_proximity_damage(
            roads,
            buildings,
            distance_m,
        )

        if road_analysis.empty:
            raise ValueError("Road analysis returned no features.")

        if road_analysis["OBJECTID"].isna().any():
            raise ValueError("Missing road OBJECTID values.")

        if road_analysis["OBJECTID"].duplicated().any():
            raise ValueError("Duplicate road OBJECTID values.")

        road_analysis.geometry = road_analysis.geometry.force_2d()
        road_analysis = road_analysis.to_crs("EPSG:4326")

        geojson = json.loads(
            road_analysis.to_json(
                na="null",
                drop_id=False,
            )
        )

        return {
            "type": "FeatureCollection",
            "features": geojson["features"],
            "layer_name": "road_damage_proximity",
            "feature_count": len(geojson["features"]),
            "distance_m": distance_m,
            "truncated": False,
        }

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Required spatial dataset is unavailable.",
        ) from exc

    except Exception as exc:
        logger.exception("Failed to generate roads GeoJSON")

        raise HTTPException(
            status_code=500,
            detail="Unable to generate roads GeoJSON.",
        ) from exc

@router.get("/hotspots")
def get_debris_hotspots(
    eps: float = Query(
        default=250.0,
        gt=0,
        allow_inf_nan=False,
    ),
    min_samples: int = Query(default=5, ge=1),
) -> dict[str, Any]:
    """Return DBSCAN clusters and assignments using projected CRS units."""

    return _run_analysis(
        analyze_debris_clustering,
        eps=eps,
        min_samples=min_samples,
    )

@router.get("/debris/geojson")
def get_debris_geojson(
    eps: float = Query(default=250.0, gt=0, allow_inf_nan=False),
    min_samples: int = Query(default=5, ge=1),
) -> dict[str, Any]:
    """Return debris cells with their DBSCAN cluster assignments."""

    try:
        clustering_result = _run_analysis(
            analyze_debris_clustering,
            eps=eps,
            min_samples=min_samples,
        )

        assignments = pd.DataFrame(clustering_result["assignments"])

        debris = load_vector_layer(
            PROJECT_ROOT,
            "unep_debris_gaza",
        )

        if debris.empty or assignments.empty:
            raise ValueError("Debris data or clustering assignments are empty.")

        if not debris.index.is_unique or debris.index.isna().any():
            raise ValueError("Debris source FIDs must be unique and non-null.")

        if assignments["source_id"].isna().any():
            raise ValueError("Clustering assignments contain missing source IDs.")

        if assignments["source_id"].duplicated().any():
            raise ValueError("Clustering assignments contain duplicate source IDs.")

        assignments["source_id"] = assignments["source_id"].astype(int)

        if set(debris.index) != set(assignments["source_id"]):
            raise ValueError("Debris features and clustering assignments do not match.")

        assignments = assignments.set_index("source_id")

        debris["cluster_id"] = assignments["cluster_id"]
        debris["debris_tonnes"] = assignments["debris_tonnes"]

        debris.geometry = debris.geometry.force_2d()
        debris = debris.to_crs("EPSG:4326")

        geojson = json.loads(
            debris.to_json(na="null", drop_id=False)
        )

        return {
            "type": "FeatureCollection",
            "layer_name": "debris_clusters",
            "features": geojson["features"],
            "feature_count": len(geojson["features"]),
            "cluster_count": clustering_result["cluster_count"],
            "noise_cells": clustering_result["noise_cells"],
            "truncated": False,
        }

    except HTTPException:
        raise

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Required spatial dataset is unavailable.",
        ) from exc

    except Exception as exc:
        logger.exception("Failed to generate debris GeoJSON")
        raise HTTPException(
            status_code=500,
            detail="Unable to generate debris GeoJSON.",
        ) from exc

@router.get("/hotspots/geojson")
def get_hotspots_geojson(
    eps: float = Query(default=250.0, gt=0, allow_inf_nan=False),
    min_samples: int = Query(default=5, ge=1),
) -> dict[str, Any]:
    """Return dissolved GeoJSON geometries for DBSCAN debris clusters."""

    try:
        clustering_result = _run_analysis(
            analyze_debris_clustering,
            eps=eps,
            min_samples=min_samples,
        )

        assignments = pd.DataFrame(clustering_result["assignments"])
        debris = load_vector_layer(PROJECT_ROOT, "unep_debris_gaza")

        if debris.empty or assignments.empty:
            raise ValueError("Debris data or clustering assignments are empty.")

        if not debris.index.is_unique or debris.index.isna().any():
            raise ValueError("Debris source FIDs must be unique and non-null.")

        if assignments["source_id"].isna().any():
            raise ValueError("Clustering assignments contain missing source IDs.")

        if assignments["source_id"].duplicated().any():
            raise ValueError("Clustering assignments contain duplicate source IDs.")

        assignments["source_id"] = assignments["source_id"].astype(int)

        if set(debris.index) != set(assignments["source_id"]):
            raise ValueError("Debris features and clustering assignments do not match.")

        assignments = assignments.set_index("source_id")

        debris["cluster_id"] = assignments["cluster_id"]
        debris["debris_tonnes"] = assignments["debris_tonnes"]

        # Exclude DBSCAN noise points.
        clustered_debris = debris[debris["cluster_id"] != -1].copy()

        if clustered_debris.empty:
            return {
                "type": "FeatureCollection",
                "layer_name": "debris_hotspots",
                "features": [],
                "feature_count": 0,
                "noise_cells": clustering_result["noise_cells"],
                "truncated": False,
            }

        # Dissolve debris cells into one geometry per cluster.
        hotspot_records = []

        for cluster_id, group in clustered_debris.groupby("cluster_id"):
            known_values = group["debris_tonnes"].dropna()

            hotspot_records.append(
                {
                    "cluster_id": int(cluster_id),
                    "cell_count": int(len(group)),
                    "known_debris_cells": int(len(known_values)),
                    "missing_debris_cells": int(group["debris_tonnes"].isna().sum()),
                    "total_debris_tonnes": (
                        float(known_values.sum()) if len(known_values) else None
                    ),
                    "geometry": unary_union(group.geometry.tolist()),
                }
            )

        hotspots = gpd.GeoDataFrame(
            hotspot_records,
            geometry="geometry",
            crs=debris.crs,
        )

        hotspots.geometry = hotspots.geometry.force_2d()
        hotspots = hotspots.to_crs("EPSG:4326")

        geojson = json.loads(
            hotspots.to_json(na="null", drop_id=False)
        )

        return {
            "type": "FeatureCollection",
            "layer_name": "debris_hotspots",
            "features": geojson["features"],
            "feature_count": len(geojson["features"]),
            "noise_cells": clustering_result["noise_cells"],
            "truncated": False,
        }

    except HTTPException:
        raise

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Required spatial dataset is unavailable.",
        ) from exc

    except Exception as exc:
        logger.exception("Failed to generate hotspot GeoJSON")
        raise HTTPException(
            status_code=500,
            detail="Unable to generate hotspot GeoJSON.",
        ) from exc

@router.get("/residential-exposure")
def get_residential_exposure() -> dict[str, Any]:
    """Return damage-site exposure statistics for residential areas."""

    return _run_analysis(analyze_residential_exposure)


@router.get("/population-exposure")
def get_population_exposure() -> dict[str, Any]:
    """Return WorldPop zonal estimates, not current population counts."""

    return _run_analysis(analyze_population_exposure)



@router.get("/population-exposure/geojson")
def get_population_exposure_geojson() -> dict[str, Any]:
    """Return precomputed residential population estimates with geometries."""

    output_path = PROJECT_ROOT / "data/processed/residential_population_exposure.geojson"

    try:
        with output_path.open(encoding="utf-8") as file:
            geojson = json.load(file)

        if geojson.get("type") != "FeatureCollection":
            raise ValueError("Population exposure output is not a FeatureCollection.")

        features = geojson.get("features")
        if not isinstance(features, list):
            raise ValueError("Population exposure features are missing or invalid.")

        return {
            "type": "FeatureCollection",
            "features": features,
            "layer_name": "residential_population_exposure",
            "feature_count": len(features),
            "truncated": False,
        }

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Precomputed population exposure dataset is unavailable.",
        ) from exc

    except (json.JSONDecodeError, ValueError) as exc:
        logger.exception("Invalid population exposure GeoJSON")
        raise HTTPException(
            status_code=500,
            detail="Unable to read population exposure GeoJSON.",
        ) from exc

    except Exception as exc:
        logger.exception("Failed to load population exposure GeoJSON")
        raise HTTPException(
            status_code=500,
            detail="Unable to load population exposure GeoJSON.",
        ) from exc



@router.get("/population-near-debris/geojson")
def get_population_near_debris_geojson(
    distance_m: float = Query(default=100.0, gt=0, allow_inf_nan=False),
) -> dict[str, Any]:
    """Return dissolved debris-buffer geometry and population statistics."""

    try:
        exposure = analyze_population_near_debris(
            PROJECT_ROOT,
            distance_m=distance_m,
        )

        return serialize_feature_collection(
            exposure,
            layer_name="population_near_debris_exposure",
            id_fields=("layer", "distance_m"),
        )

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Required population exposure dataset is unavailable.",
        ) from exc

    except Exception as exc:
        logger.exception("Failed to generate population-near-debris GeoJSON")
        raise HTTPException(
            status_code=500,
            detail="Unable to generate population-near-debris GeoJSON.",
        ) from exc


@router.get("/priority")
def get_priority_ranking() -> dict[str, Any]:
    """Return relative residential-area priority scores and ranks."""

    return _run_analysis(analyze_priority_scoring)


@router.get("/priority/geojson")
def get_priority_geojson() -> dict[str, Any]:
    """Return residential priority scores joined with spatial geometries."""

    try:
        # Run existing priority analysis
        priority_result = _run_analysis(analyze_priority_scoring)

        priority_data = pd.DataFrame(
            priority_result["priority_by_residential_area"]
        )

        if priority_data.empty:
            raise ValueError("Priority analysis returned no results.")

        # Load residential geometries
        residential = load_vector_layer(
            PROJECT_ROOT,
            "residential_areas_gaza",
        )

        if residential.empty:
            raise ValueError("Residential layer is empty.")

        # Validate join identifiers
        if (
            residential["osm_id"].isna().any()
            or priority_data["osm_id"].isna().any()
        ):
            raise ValueError("Missing osm_id values.")

        if (
            residential["osm_id"].duplicated().any()
            or priority_data["osm_id"].duplicated().any()
        ):
            raise ValueError("Duplicate osm_id values found.")

        # Normalize identifiers for reliable joining
        residential["_join_id"] = residential["osm_id"].astype(str)
        priority_data["_join_id"] = priority_data["osm_id"].astype(str)

        # Join priority attributes with residential geometries
        priority_fields = [
            column
            for column in priority_data.columns
            if column not in ["osm_id", "name", "_join_id"]
        ]

        merged = residential.merge(
            priority_data[["_join_id"] + priority_fields],
            on="_join_id",
            how="left",
            validate="one_to_one",
        )

        merged = merged.drop(columns=["_join_id"])

        if merged["priority_score"].isna().any():
            raise ValueError(
                "Some residential areas have no matching priority results."
            )

        # Prepare WGS84 GeoJSON
        merged.geometry = merged.geometry.force_2d()
        merged = merged.to_crs("EPSG:4326")

        geojson = json.loads(
            merged.to_json(
                na="null",
                drop_id=False,
            )
        )

        return {
            "type": "FeatureCollection",
            "features": geojson["features"],
            "layer_name": "residential_priority",
            "feature_count": len(geojson["features"]),
            "matched_count": len(merged),
            "truncated": False,
        }

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Required spatial dataset is unavailable.",
        ) from exc

    except Exception as exc:
        logger.exception("Failed to generate priority GeoJSON")

        raise HTTPException(
            status_code=500,
            detail="Unable to generate priority GeoJSON.",
        ) from exc
