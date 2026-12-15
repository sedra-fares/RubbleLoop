from pathlib import Path

from fastapi import FastAPI, HTTPException, Query

from rubbleloop.data_access.spatial import (
    get_population_info,
    get_vector_info,
    list_available_layers,
    load_vector_layer,
)

from rubbleloop.backend.schemas import (
    LayerMetadata,
    GeoJSONFeatureCollection,
    PopulationMetadata,
)

from rubbleloop.backend.analysis import router as analysis_router
from rubbleloop.backend.assistant import router as assistant_router

import json
import logging

from pyproj import Transformer

from typing import Literal

from datetime import date

from rubbleloop.backend.areas import (
    router as areas_router,
    resolve_area_geometry,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]

app = FastAPI(
    title="RubbleLoop API",
    description="Spatial decision support API for debris management and reconstruction in Gaza.",
    version="0.1.0",
)

app.include_router(areas_router)
app.include_router(analysis_router)
app.include_router(assistant_router)

def _serialize_spatial_attribute(value):
    """Convert temporal spatial attributes into JSON-compatible values."""
    if isinstance(value, date):
        return value.isoformat()

    raise TypeError(
        f"Object of type {type(value).__name__} is not JSON serializable"
    )

@app.get("/")
def root():
    return {
        "name": "RubbleLoop API",
        "version": "0.1.0",
        "documentation": "/docs",
    }


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/layers")
def get_layers():
    return list_available_layers(PROJECT_ROOT)


@app.get(
    "/layers/{layer_name}/metadata",
    response_model=LayerMetadata,
    tags=["Spatial Data"],
)
def get_layer_metadata(layer_name: str):
    """Return metadata for an approved vector layer."""

    available = list_available_layers(PROJECT_ROOT)

    if layer_name not in available:
        raise HTTPException(
            status_code=404,
            detail="Unknown spatial layer.",
        )

    if not available[layer_name]:
        raise HTTPException(
            status_code=503,
            detail="Spatial layer is currently unavailable.",
        )

    try:
        info = get_vector_info(PROJECT_ROOT, layer_name)
    except FileNotFoundError:
        raise HTTPException(
            status_code=503,
            detail="Spatial dataset is unavailable.",
        )
    except ValueError:
        raise HTTPException(
            status_code=500,
            detail="Unable to read spatial layer metadata.",
        )

    return {
        "layer_name": layer_name,
        **info,
    }


@app.get(
    "/layers/{layer_name}/features",
    response_model=GeoJSONFeatureCollection,
    tags=["Spatial Data"],
    responses={
        404: {"description": "Unknown spatial layer"},
        422: {"description": "Invalid request parameters"},
        503: {"description": "Dataset unavailable"},
        500: {"description": "Spatial data processing error"},
    },
)

def get_layer_features(
    layer_name: str,
    limit: int = Query(default=500, ge=1, le=5000),
    bbox: str | None = Query(
        default=None,
        description="west,south,east,north in EPSG:4326",
    ),
    area_type: Literal[
        "governorate",
        "locality",
        "neighborhood",
    ] | None = Query(default=None),
    area_code: str | None = Query(
        default=None,
        min_length=1,
    ),
    offset: int = Query(default=0, ge=0),
):
    """Return spatial features as WGS84 GeoJSON."""

    bounds = None
    area_geometry = None

    if (area_type is None) != (area_code is None):
        raise HTTPException(
            status_code=422,
            detail="area_type and area_code must be provided together.",
        )

    if bbox is not None and area_type is not None:
        raise HTTPException(
            status_code=422,
            detail="Use either bbox or geographic area filtering.",
        )

    if bbox is not None:
        try:
            west, south, east, north = map(
                float, bbox.split(",")
            )

            if not (
                -180 <= west < east <= 180
                and -90 <= south < north <= 90
            ):
                raise ValueError("Invalid bounds")

            bounds = (west, south, east, north)

        except ValueError:
            raise HTTPException(
                status_code=422,
                detail=(
                    "bbox must contain valid coordinates: "
                    "west,south,east,north."
                ),
            )

    try:
        available = list_available_layers(PROJECT_ROOT)

        if layer_name not in available:
            raise HTTPException(
                status_code=404,
                detail="Unknown spatial layer.",
            )

        if not available[layer_name]:
            raise HTTPException(
                status_code=503,
                detail="Spatial layer is currently unavailable.",
            )

        info = get_vector_info(PROJECT_ROOT, layer_name)

        if area_type is not None:
            area_geometry = resolve_area_geometry(
                area_type,
                area_code,
            )

            bounds = area_geometry.bounds

        if bounds is None and info["feature_count"] > 20000:
            raise HTTPException(
                status_code=422,
                detail="A bounding box is required for large layers.",
            )

        native_bbox = None

        if bounds is not None:
            transformer = Transformer.from_crs(
                "EPSG:4326",
                info["crs"],
                always_xy=True,
            )

            native_bbox = transformer.transform_bounds(
                *bounds,
                densify_pts=21,
                errcheck=True,
            )

        gdf = load_vector_layer(
            PROJECT_ROOT,
            layer_name,
            bbox=native_bbox,
        )

        if gdf.crs is None:
            raise ValueError("Missing spatial CRS")

        if area_geometry is not None:
            geographic_geometry = gdf.to_crs(
                "EPSG:4326"
            ).geometry

            gdf = gdf.loc[
                geographic_geometry.intersects(area_geometry)
            ].copy()

        matched_count = len(gdf)

        gdf = gdf.sort_index().iloc[offset:offset + limit].copy()

        gdf.geometry = gdf.geometry.force_2d()
        gdf = gdf.to_crs("EPSG:4326")

        result = json.loads(
            gdf.to_json(
                na="null",
                drop_id=False,
                default=_serialize_spatial_attribute,
            )
        )

        return {
            "type": "FeatureCollection",
            "features": result["features"],
            "layer_name": layer_name,
            "feature_count": len(result["features"]),
            "matched_count": matched_count,
            "truncated": matched_count > offset + limit,
        }

    except HTTPException:
        raise

    except FileNotFoundError:
        raise HTTPException(
            status_code=503,
            detail="Spatial dataset is unavailable.",
        )

    except Exception:
        logging.getLogger(__name__).exception(
            "Failed to retrieve spatial features"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to process spatial features.",
        )


@app.get(
    "/population/metadata",
    response_model=PopulationMetadata,
    tags=["Spatial Data"],
    responses={
        503: {"description": "Population dataset unavailable"},
        500: {"description": "Population data processing error"},
    },
)
def get_population_metadata():
    """Return metadata for the approved WorldPop raster."""

    try:
        info = get_population_info(PROJECT_ROOT)

        return {
            "crs": (
                info["crs"].to_string()
                if info["crs"] is not None
                else None
            ),
            "width": info["width"],
            "height": info["height"],
            "bounds": list(info["bounds"]),
            "transform": list(info["transform"])[:6],
            "nodata": info["nodata"],
            "dtype": info["dtype"],
        }

    except FileNotFoundError:
        raise HTTPException(
            status_code=503,
            detail="Population dataset is unavailable.",
        )

    except Exception:
        logging.getLogger(__name__).exception(
            "Failed to retrieve population metadata"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to read population metadata.",
        )