"""Geographic area selection APIs for RubbleLoop."""

import logging
from pathlib import Path

import pandas as pd

from fastapi import APIRouter, HTTPException, Query

from rubbleloop.backend.schemas import (
    GovernorateItem,
    LocalityItem,
    NeighborhoodItem,
    AreaGeometry,
)

from rubbleloop.data_access.supplementary import (
    load_localities,
    load_neighborhoods,
    load_neighborhood_locality_relationships,
)

from typing import Literal
from shapely import force_2d
from shapely.geometry import mapping

from rubbleloop.data_access.supplementary import load_pcbs_population
from rubbleloop.backend.schemas import LocalityPopulation

GOVERNORATE_NAMES = {
    "2455": {"name_en": "North Gaza", "name_ar": "شمال غزة"},
    "2460": {"name_en": "Gaza", "name_ar": "غزة"},
    "2465": {"name_en": "Deir al Balah", "name_ar": "دير البلح"},
    "2470": {"name_en": "Khan Yunis", "name_ar": "خان يونس"},
    "2475": {"name_en": "Rafah", "name_ar": "رفح"},
}

PROJECT_ROOT = Path(__file__).resolve().parents[3]

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/areas",
    tags=["Geographic Areas"],
    responses={
        404: {"description": "Unknown geographic area"},
        503: {"description": "Supplementary dataset unavailable"},
        500: {"description": "Data processing error"},
    },
)


def read_data(loader):
    """Read supplementary data with consistent error handling."""

    try:
        return loader(PROJECT_ROOT)

    except FileNotFoundError:
        raise HTTPException(
            status_code=503,
            detail="Supplementary dataset is unavailable.",
        )

    except Exception:
        logger.exception("Failed to read supplementary data")

        raise HTTPException(
            status_code=500,
            detail="Unable to read geographic data.",
        )


def optional_text(value):
    """Preserve missing text values as null."""

    return None if pd.isna(value) else str(value)


@router.get(
    "/governorates",
    response_model=list[GovernorateItem],
)
def get_governorates():
    """List available PCBS governorates."""

    localities = read_data(load_localities)

    counts = (
        localities.groupby("governorate_code")
        ["locality_code"]
        .nunique()
    )

    return [
        {
            "governorate_code": str(code),
            "locality_count": int(count),
            "name_en": GOVERNORATE_NAMES.get(
                str(code), {}
            ).get("name_en"),
            "name_ar": GOVERNORATE_NAMES.get(
                str(code), {}
            ).get("name_ar"),
        }
        for code, count in counts.items()
    ]


@router.get(
    "/localities",
    response_model=list[LocalityItem],
)
def get_localities(
    governorate_code: str | None = Query(
        default=None,
        min_length=1,
    ),
):
    """List localities, optionally filtered by governorate."""

    localities = read_data(load_localities)

    if governorate_code is not None:
        localities = localities[
            localities["governorate_code"].astype(str)
            == governorate_code
        ]

        if localities.empty:
            raise HTTPException(
                status_code=404,
                detail="Unknown governorate code.",
            )

    return [
        {
            "locality_code": str(row["locality_code"]),
            "governorate_code": str(row["governorate_code"]),
            "name_ar": optional_text(row["NAMEAR"]),
            "name_en": optional_text(row["NAMEEN"]),
        }
        for _, row in localities.sort_values(
            "locality_code"
        ).iterrows()
    ]


@router.get(
    "/neighborhoods",
    response_model=list[NeighborhoodItem],
)
def get_neighborhoods(
    locality_code: str | None = Query(
        default=None,
        min_length=1,
    ),
):
    """List neighborhoods using spatial intersection relationships."""

    neighborhoods = read_data(load_neighborhoods)

    if locality_code is not None:
        localities = read_data(load_localities)

        valid_codes = set(
            localities["locality_code"].astype(str)
        )

        if locality_code not in valid_codes:
            raise HTTPException(
                status_code=404,
                detail="Unknown locality code.",
            )

        relationships = read_data(
            load_neighborhood_locality_relationships
        )

        matching_codes = relationships.loc[
            relationships["locality_code"].astype(str)
            == locality_code,
            "neighborhood_code",
        ].astype(str)

        neighborhoods = neighborhoods[
            neighborhoods["neighborhood_code"]
            .astype(str)
            .isin(matching_codes)
        ]

    return [
        {
            "neighborhood_code": str(
                row["neighborhood_code"]
            ),
            "name": optional_text(row["Neighbourh"]),
            "governorate_name": optional_text(
                row["Governorat"]
            ),
        }
        for _, row in neighborhoods.sort_values(
            "neighborhood_code"
        ).iterrows()
    ]

def resolve_area_geometry(area_type, area_code):
    """Resolve the selected geographic area."""

    if area_type == "governorate":
        data = read_data(load_localities)
        code_column = "governorate_code"

    elif area_type == "locality":
        data = read_data(load_localities)
        code_column = "locality_code"

    elif area_type == "neighborhood":
        data = read_data(load_neighborhoods)
        code_column = "neighborhood_code"

    else:
        raise HTTPException(
            status_code=422,
            detail="Invalid area type.",
        )

    selected = data[
        data[code_column].astype(str) == area_code
    ]

    if selected.empty:
        raise HTTPException(
            status_code=404,
            detail="Unknown geographic area.",
        )

    try:
        selected = selected[
            selected.geometry.notna()
            & ~selected.geometry.is_empty
        ]

        if selected.empty:
            raise ValueError("No usable geometry")

        geometry = selected.to_crs(
            "EPSG:4326"
        ).geometry.union_all()

        geometry = force_2d(geometry)

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError("Invalid area geometry")

        return geometry

    except Exception:
        logger.exception("Failed to resolve area geometry")

        raise HTTPException(
            status_code=500,
            detail="Unable to process area geometry.",
        )


@router.get(
    "/geometry",
    response_model=AreaGeometry,
)
def get_area_geometry(
    area_type: Literal[
        "governorate",
        "locality",
        "neighborhood",
    ],
    area_code: str = Query(min_length=1),
):
    """Return selected area geometry as WGS84 GeoJSON."""

    geometry = resolve_area_geometry(
        area_type,
        area_code,
    )

    return {
        "type": "Feature",
        "properties": {
            "area_type": area_type,
            "area_code": area_code,
        },
        "geometry": mapping(geometry),
        "bbox": list(geometry.bounds),
    }

@router.get(
    "/population",
    response_model=LocalityPopulation,
)
def get_locality_population(
    locality_code: str = Query(min_length=1),
    year: int = Query(default=2025, ge=2017, le=2026),
):
    """Return PCBS population projection for a locality."""

    localities = read_data(load_localities)

    if not localities["locality_code"].astype(str).eq(
        locality_code
    ).any():
        raise HTTPException(
            status_code=404,
            detail="Unknown locality code.",
        )

    data = read_data(load_pcbs_population)

    selected = data[
        (data["locality_code"].astype(str) == locality_code)
        & (data["year"] == year)
    ]

    if selected.empty:
        raise HTTPException(
            status_code=404,
            detail="Population data not available.",
        )

    if len(selected) != 1 or selected[
        ["population", "data_type"]
    ].isna().any().any():
        raise HTTPException(
            status_code=500,
            detail="Invalid population data.",
        )

    record = selected.iloc[0]

    return {
        "locality_code": locality_code,
        "year": int(record["year"]),
        "population": int(record["population"]),
        "data_type": str(record["data_type"]),
    }