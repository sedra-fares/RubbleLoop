
"""MCP tools for RubbleLoop geographic integration."""

from pathlib import Path

from rubbleloop.data_access.geography import (
    AreaType,
    resolve_location as resolve_geographic_location,
)
from shapely.geometry import mapping

from rubbleloop.data_access.geography import (
    resolve_area_geometry,
)
import geopandas as gpd
from typing import Annotated
from pydantic import Field

from rubbleloop.mcp_server.spatial_output import spatial_result
from rubbleloop.mcp_server.schemas import (
    LocationResolutionOutput,
    LocalityPopulationOutput,
    AreaRelationshipsOutput,
    AreaGeometryOutput,
    FeaturesByAreaOutput,
)
from rubbleloop.data_access.spatial import (
    load_vector_layer,
    get_vector_info,
)
from rubbleloop.data_access.supplementary import (
    load_localities,
    load_pcbs_population,
)
from typing import Literal

from rubbleloop.data_access.geography import (
    build_geographic_catalog,
)

from rubbleloop.data_access.supplementary import (
    load_neighborhood_locality_relationships,
)

from rubbleloop.mcp_server.analysis_tools import _json_safe


PROJECT_ROOT = Path(__file__).resolve().parents[3]

VectorLayer = Literal[
    "unep_debris_gaza",
    "unosat_buildings_gaza",
    "unosat_roads_gaza",
    "osm_buildings_gaza",
    "osm_roads_gaza",
    "residential_areas_gaza",
    "critical_facility_points_gaza",
    "critical_facility_polygons_gaza",
    "gaza_boundary",
]


def get_features_by_area(
    layer_name: VectorLayer,
    area_type: AreaType,
    area_code: Annotated[str, Field(min_length=1, pattern=r"\S")],
    limit: Annotated[int, Field(ge=1, le=100, strict=True)] = 20,
) -> FeaturesByAreaOutput:
    """Retrieve spatial features intersecting a geographic area.

    Args:
        layer_name: Approved RubbleLoop vector layer.
        area_type: Governorate, locality, or neighborhood.
        area_code: Exact geographic identifier.
        limit: Maximum returned feature records (1-100).

    Returns the total number of intersecting features
    and a limited set of their attributes.

    Features are selected by intersection, not clipped.
    """

    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    area_geometry = resolve_area_geometry(
        area_type=area_type,
        area_code=area_code,
        repository_root=PROJECT_ROOT,
    )

    layer_info = get_vector_info(
        PROJECT_ROOT,
        layer_name,
    )

    if not layer_info["crs"]:
        raise ValueError("Spatial layer has no CRS")

    # Transform the area into the layer's native CRS.
    native_area = gpd.GeoSeries(
        [area_geometry],
        crs="EPSG:4326",
    ).to_crs(layer_info["crs"]).iloc[0]

    # Bounding-box filtering reduces the amount of data read.
    features = load_vector_layer(
        PROJECT_ROOT,
        layer_name,
        bbox=tuple(native_area.bounds),
    )

    # Apply the exact spatial intersection predicate.
    matched = features.loc[
        features.geometry.intersects(native_area)
    ].copy()

    # Limit returned records, not the total match count.
    selected = matched.sort_index().head(limit)

    results = []

    for source_id, row in selected.iterrows():
        attributes = row.drop(
            labels=[selected.geometry.name]
        ).to_dict()

        results.append({
            "source_fid": str(source_id),
            "attributes": attributes,
        })

    return spatial_result(FeaturesByAreaOutput, _json_safe({
        "layer_name": layer_name,
        "area_type": area_type,
        "area_code": area_code,
        "selection_method": "spatial_intersection",
        "total_layer_features": layer_info["feature_count"],
        "matched_features": len(matched),
        "returned_features": len(results),
        "truncated": len(matched) > limit,
        "results": results,
        "limitations": [
            "Features are selected by intersection, not clipped.",
            "Features may extend outside the selected area.",
            "Returned records are not ranked by importance.",
            "Feature counts do not necessarily represent unique real-world objects.",
            "Whole-feature quantities must not be interpreted as area-specific totals.",
        ],
    }))


def resolve_location(
    name: Annotated[str, Field(min_length=1, pattern=r"\S")],
    area_type: AreaType | None = None,
) -> LocationResolutionOutput:
    """Resolve an Arabic or English geographic name or code.

    Args:
        name: Geographic name, alias, or identifier.
        area_type: Optional geographic level: governorate,
            locality, or neighborhood.

    Returns resolved, ambiguous, or not_found status.
    Ambiguous matches require clarification.
    """

    result = resolve_geographic_location(
        name=name,
        area_type=area_type,
        repository_root=PROJECT_ROOT,
    )

    return spatial_result(LocationResolutionOutput,
        _json_safe(result)
    )


def get_locality_population(
    locality_code: Annotated[str, Field(min_length=1, pattern=r"\S")],
    year: Annotated[int, Field(ge=2017, le=2026, strict=True)] = 2025,
) -> LocalityPopulationOutput:
    """Return PCBS population projections for a locality.

    Args:
        locality_code: Exact PCBS locality identifier.
        year: Projection year between 2017 and 2026.

    These are pre-2023 population projections, not
    observed current population or displacement estimates.
    """

    if type(year) is not int or not 2017 <= year <= 2026:
        raise ValueError("year must be between 2017 and 2026")

    localities = load_localities(PROJECT_ROOT)

    selected_locality = localities[
        localities["locality_code"].astype(str)
        == locality_code
    ]

    if selected_locality.empty:
        raise ValueError(
            f"Unknown locality code: {locality_code}"
        )

    if len(selected_locality) != 1:
        raise ValueError("Duplicate locality identifier")

    population = load_pcbs_population(
        PROJECT_ROOT,
        year=year,
    )

    selected_population = population[
        population["locality_code"].astype(str)
        == locality_code
    ]

    if selected_population.empty:
        raise ValueError(
            "Population projection is unavailable"
        )

    if len(selected_population) != 1:
        raise ValueError("Duplicate population records")

    if selected_population[
        ["population", "data_type"]
    ].isna().any().any():
        raise ValueError("Incomplete population record")

    locality = selected_locality.iloc[0]
    record = selected_population.iloc[0]

    return spatial_result(LocalityPopulationOutput,
        _json_safe({
            "area_type": "locality",
            "locality_code": locality_code,
            "name_en": locality["NAMEEN"],
            "name_ar": locality["NAMEAR"],
            "year": int(record["year"]),
        "population": int(record["population"]),
        "data_type": str(record["data_type"]),
        "source": "PCBS",
        "unit": "people",
        "limitations": [
            "Population values are pre-2023 projections.",
            "Results do not represent observed current population.",
            "Post-2023 displacement is not reflected.",
        ],
    }))


def get_area_relationships(
    area_type: Literal["locality", "neighborhood"],
    area_code:Annotated[str, Field(min_length=1, pattern=r"\S")],
) -> AreaRelationshipsOutput:
    """Return spatial relationships between localities and neighborhoods.

    Args:
        area_type: Locality or neighborhood.
        area_code: Exact geographic identifier.

    Returns all intersecting areas, intersection sizes,
    neighborhood coverage percentages, and dominant
    locality indicators.

    Relationships represent spatial intersections,
    not official administrative membership.
    """

    if area_type not in ("locality", "neighborhood"):
        raise ValueError("Invalid area_type")

    catalog = build_geographic_catalog(PROJECT_ROOT)

    area_lookup = {
        (area["area_type"], area["area_code"]): area
        for area in catalog
    }

    selected_area = area_lookup.get(
        (area_type, area_code)
    )

    if selected_area is None:
        raise ValueError(
            f"Unknown {area_type} code: {area_code}"
        )

    relationships = (
        load_neighborhood_locality_relationships(
            PROJECT_ROOT
        )
    )

    if area_type == "locality":
        selected = relationships[
            relationships["locality_code"].astype(str)
            == area_code
        ]
        related_type = "neighborhood"
        related_code_field = "neighborhood_code"

    else:
        selected = relationships[
            relationships["neighborhood_code"].astype(str)
            == area_code
        ]
        related_type = "locality"
        related_code_field = "locality_code"

    selected = selected.sort_values(
        "neighborhood_share_pct",
        ascending=False,
    )

    results = []

    for _, row in selected.iterrows():
        related_code = str(row[related_code_field])

        related_area = area_lookup.get(
            (related_type, related_code)
        )

        if related_area is None:
            raise ValueError(
                f"Unknown related area: {related_code}"
            )

        results.append({
            "related_area": related_area,
            "neighborhood_code": str(
                row["neighborhood_code"]
            ),
            "locality_code": str(
                row["locality_code"]
            ),
            "intersection_m2": float(
                row["intersection_m2"]
            ),
            "neighborhood_area_m2": float(
                row["neighborhood_area_m2"]
            ),
            "neighborhood_share_pct": float(
                row["neighborhood_share_pct"]
            ),
            "is_dominant": bool(row["is_dominant"]),
        })

    return spatial_result(AreaRelationshipsOutput,
        _json_safe({
            "selected_area": selected_area,
            "related_area_type": related_type,
            "relationship_type": "spatial_intersection",
            "total_relationships": len(results),
            "dominant_relationships": sum(
            row["is_dominant"] for row in results
        ),
        "results": results,
        "limitations": [
            "Relationships are based on spatial intersections.",
            "They do not establish official administrative membership.",
            "A neighborhood may intersect multiple localities.",
            "Percentages represent shares of neighborhood area.",
            "Small intersections may result from boundary differences.",
        ],
    }))


def get_area_geometry(
    area_type: AreaType,
    area_code:Annotated[str, Field(min_length=1, pattern=r"\S")],
) -> AreaGeometryOutput:
    """Return geographic boundaries as WGS84 GeoJSON.

    Args:
        area_type: Governorate, locality, or neighborhood.
        area_code: Exact geographic identifier.

    Governorate geometries are derived from the union
    of their PCBS locality polygons.
    """

    geometry = resolve_area_geometry(
        area_type=area_type,
        area_code=area_code,
        repository_root=PROJECT_ROOT,
    )

    return AreaGeometryOutput.model_validate(
        _json_safe({
            "type": "Feature",
            "properties": {
                "area_type": area_type,
                "area_code": area_code,
            },
            "geometry": mapping(geometry),
            "bbox": list(geometry.bounds),
        })
    )
