
"""Read-only spatial analysis APIs for RubbleLoop."""

import logging
from math import isfinite
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from pyproj import CRS as PyprojCRS
from rasterio.crs import CRS as RasterioCRS

from rubbleloop.analysis.debris_distribution import analyze_debris_distribution
from rubbleloop.analysis.building_damage_distribution import analyze_building_damage_distribution
from rubbleloop.analysis.debris_clustering import analyze_debris_clustering
from rubbleloop.analysis.residential_exposure import analyze_residential_exposure
from rubbleloop.analysis.population_exposure import analyze_population_exposure
from rubbleloop.analysis.priority_scoring import analyze_priority_scoring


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
    """Preserve analysis values while converting scientific Python types."""

    if value is None or value is pd.NA or value is pd.NaT:
        return None

    if isinstance(value, (RasterioCRS, PyprojCRS)):
        return value.to_string()

    if isinstance(value, np.generic):
        return _json_safe(value.item())

    if isinstance(value, float):
        return value if isfinite(value) else None

    if isinstance(value, (str, int, bool)):
        return value

    if isinstance(value, dict):
        return {
            key: _json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]

    raise TypeError(
        f"Unsupported analysis value type: {type(value).__name__}"
    )


def _run_analysis(function, **kwargs) -> dict[str, Any]:
    """Execute an existing spatial analysis function."""

    try:
        return _json_safe(function(PROJECT_ROOT, **kwargs))

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Required analysis dataset is unavailable.",
        ) from exc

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


@router.get("/residential-exposure")
def get_residential_exposure() -> dict[str, Any]:
    """Return damage-site exposure statistics for residential areas."""

    return _run_analysis(analyze_residential_exposure)


@router.get("/population-exposure")
def get_population_exposure() -> dict[str, Any]:
    """Return WorldPop zonal estimates, not current population counts."""

    return _run_analysis(analyze_population_exposure)


@router.get("/priority")
def get_priority_ranking() -> dict[str, Any]:
    """Return relative residential-area priority scores and ranks."""

    return _run_analysis(analyze_priority_scoring)
