
"""Structured MCP tool response schemas for RubbleLoop."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

from rubbleloop.data_access.geography import AreaType
from .visualization import MapProfile, validate_profiles


class ToolOutput(BaseModel):
    """Base model for structured tool responses."""

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )


# ============================================================
# Shared spatial response contracts — MCP-007
# ============================================================


class SpatialAreaReference(ToolOutput):
    """Reference to a geographic area."""

    area_type: AreaType
    area_code: str = Field(min_length=1, pattern=r"\S")
    name: str | None = None


class SpatialMetric(ToolOutput):
    """A statistic derived from a spatial analysis result."""

    label: str = Field(min_length=1)
    value: int | float | None
    unit: str = Field(min_length=1)
    comparison_group: str | None = Field(
        default=None,
        pattern=r"^[a-z][a-z0-9_]*$",
        exclude_if=lambda value: value is None,
    )


class SpatialFeatureReference(ToolOutput):
    """Reference to an existing spatial feature."""

    layer_name: str = Field(min_length=1, pattern=r"\S")
    id_field: str = Field(min_length=1, pattern=r"\S")
    feature_ids: list[str] = Field(min_length=1)
    eps: float | None = Field(default=None, gt=0, strict=True, exclude_if=lambda v: v is None)
    min_samples: int | None = Field(default=None, ge=1, strict=True, exclude_if=lambda v: v is None)
    distance_m: float | None = Field(default=None, gt=0, strict=True, exclude_if=lambda v: v is None)


class SpatialMetadata(ToolOutput):
    """Structured spatial context for an MCP tool result."""

    analysis_type: str = Field(min_length=1, pattern=r"\S")
    map_profiles: list[MapProfile] = Field(default_factory=list, exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def check_profiles(self):
        validate_profiles(self.map_profiles, self.areas, self.feature_refs)
        return self

    areas: list[SpatialAreaReference] = Field(
        default_factory=list
    )

    metrics: list[SpatialMetric] = Field(
        default_factory=list
    )

    feature_refs: list[SpatialFeatureReference] = Field(
        default_factory=list
    )

    limitations: list[str] = Field(
        default_factory=list
    )


class SpatialToolOutput(ToolOutput):
    """Base model for tools supporting spatial metadata."""

    spatial_metadata: SpatialMetadata | None = None

    @model_serializer(mode="wrap")
    def serialize_spatial_output(self, handler):
        payload = handler(self)

        if self.spatial_metadata is None:
            payload.pop("spatial_metadata", None)

        return payload



# ============================================================
# Residential debris exposure
# ============================================================


class ResidentialDebrisRecord(ToolOutput):
    osm_id: str
    name: str | None
    residential_area_km2: float = Field(gt=0)
    allocated_debris_tonnes: float = Field(ge=0)
    debris_tonnes_per_km2: float = Field(ge=0)
    debris_cell_count: int = Field(ge=0)
    rank: int = Field(ge=1)


class ResidentialDebrisSummary(ToolOutput):
    total_residential_areas: int = Field(ge=0)
    total_allocated_debris_tonnes: float = Field(ge=0)


class ResidentialDebrisUnits(ToolOutput):
    allocated_debris_tonnes: str
    residential_area_km2: str
    debris_tonnes_per_km2: str


class ResidentialDebrisExposureOutput(SpatialToolOutput):
    source: str
    osm_id: str | None
    rank_by: Literal[
        "allocated_debris_tonnes",
        "debris_tonnes_per_km2",
    ]
    summary: ResidentialDebrisSummary
    units: ResidentialDebrisUnits
    returned_areas: int = Field(ge=0)
    results: list[ResidentialDebrisRecord]
    limitations: list[str]


# ============================================================
# Geographic integration
# ============================================================


class GeographicArea(ToolOutput):
    area_type: AreaType
    area_code: str
    name_en: str | None
    name_ar: str | None
    governorate_code: str | None
    governorate_name: str | None


class LocationMatch(GeographicArea):
    match_type: Literal[
        "exact_code",
        "exact_name",
        "alias",
        "compact_name",
    ]


class LocationResolutionOutput(SpatialToolOutput):
    query: str
    normalized_query: str
    area_type: AreaType | None
    status: Literal[
        "resolved",
        "ambiguous",
        "not_found",
    ]
    match_count: int = Field(ge=0)
    matches: list[LocationMatch]


class LocalityPopulationOutput(SpatialToolOutput):
    area_type: Literal["locality"]
    locality_code: str
    name_en: str | None
    name_ar: str | None
    year: int = Field(ge=2017, le=2026)
    population: int = Field(ge=0)
    data_type: str
    source: str
    unit: str
    limitations: list[str]


class AreaRelationshipRecord(ToolOutput):
    related_area: GeographicArea
    neighborhood_code: str
    locality_code: str
    intersection_m2: float = Field(ge=0)
    neighborhood_area_m2: float = Field(gt=0)
    neighborhood_share_pct: float = Field(ge=0)
    is_dominant: bool


class AreaRelationshipsOutput(SpatialToolOutput):
    selected_area: GeographicArea
    related_area_type: Literal[
        "locality",
        "neighborhood",
    ]
    relationship_type: Literal["spatial_intersection"]
    total_relationships: int = Field(ge=0)
    dominant_relationships: int = Field(ge=0)
    results: list[AreaRelationshipRecord]
    limitations: list[str]


class AreaGeometryProperties(ToolOutput):
    area_type: AreaType
    area_code: str


class GeoJSONGeometry(ToolOutput):
    type: Literal["Polygon", "MultiPolygon"]
    coordinates: list[Any]


class AreaGeometryOutput(ToolOutput):
    type: Literal["Feature"]
    properties: AreaGeometryProperties
    geometry: GeoJSONGeometry
    bbox: list[float] = Field(
        min_length=4,
        max_length=4,
    )


class SpatialFeatureRecord(ToolOutput):
    source_fid: str
    attributes: dict[str, Any]


class FeaturesByAreaOutput(SpatialToolOutput):
    layer_name: Literal[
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
    area_type: AreaType
    area_code: str
    selection_method: Literal["spatial_intersection"]
    total_layer_features: int = Field(ge=0)
    matched_features: int = Field(ge=0)
    returned_features: int = Field(ge=0)
    truncated: bool
    results: list[SpatialFeatureRecord]
    limitations: list[str]


# ============================================================
# Debris analysis
# ============================================================


class DebrisStatisticsOutput(SpatialToolOutput):
    layer: str
    crs: str
    total_cells: int = Field(ge=0)
    known_cells: int = Field(ge=0)
    missing_cells: int = Field(ge=0)
    zero_cells: int = Field(ge=0)
    positive_cells: int = Field(ge=0)
    partially_outside_boundary_cells: int = Field(ge=0)
    total_known_debris_tonnes: float = Field(ge=0)
    mean_debris_tonnes: float | None
    median_debris_tonnes: float | None
    std_debris_tonnes: float | None
    min_debris_tonnes: float | None
    max_debris_tonnes: float | None
    percentiles: dict[
        Literal["25", "50", "75"],
        float | None,
    ]


class DebrisAreaRecord(ToolOutput):
    area_km2: float = Field(gt=0)
    debris_tonnes: float = Field(ge=0)
    intersecting_debris_cells: int = Field(ge=0)
    debris_intersection_area_m2: float = Field(ge=0)
    debris_tonnes_per_km2: float | None


class LocalityDebrisRecord(DebrisAreaRecord):
    locality_code: str
    NAMEEN: str | None


class NeighborhoodDebrisRecord(DebrisAreaRecord):
    neighborhood_code: str
    Neighbourh: str | None


class DebrisByAreaOutput(SpatialToolOutput):
    area_type: Literal["locality", "neighborhood"]
    area_code: str | None
    unit: str
    source: str
    method: str
    total_available_areas: int = Field(ge=0)
    returned_areas: int = Field(ge=0)
    results: list[
        LocalityDebrisRecord | NeighborhoodDebrisRecord
    ]
    limitations: list[str]


class DebrisClusterRecord(ToolOutput):
    cluster_id: int = Field(ge=0)
    cell_count: int = Field(ge=0)
    known_debris_cells: int = Field(ge=0)
    missing_debris_cells: int = Field(ge=0)
    total_known_debris_tonnes: float = Field(ge=0)
    mean_debris_tonnes: float | None


class DebrisClustersOutput(SpatialToolOutput):
    source: str
    algorithm: Literal["DBSCAN"]
    crs: str
    eps: float = Field(gt=0)
    min_samples: int = Field(ge=1)
    total_cells: int = Field(ge=0)
    cluster_count: int = Field(ge=0)
    noise_cells: int = Field(ge=0)
    returned_clusters: int = Field(ge=0)
    unit: str
    clusters: list[DebrisClusterRecord]
    limitations: list[str]


# ============================================================
# Building damage
# ============================================================


class DamageClassRecord(ToolOutput):
    building_count: int = Field(ge=0)
    percentage: float = Field(ge=0, le=100)
    damage_class: int | None
    damage_label: str


class DamageCategoryRecord(ToolOutput):
    category: str
    building_count: int = Field(ge=0)
    percentage: float = Field(ge=0, le=100)


class GovernorateDamageRecord(ToolOutput):
    governorate: str
    damage_class: int | None
    damage_label: str
    building_count: int = Field(ge=0)


class MunicipalityDamageRecord(ToolOutput):
    municipality: str
    damage_class: int | None
    damage_label: str
    building_count: int = Field(ge=0)


class BuildingDamageOutput(SpatialToolOutput):
    source: str
    group_by: Literal[
        "damage_class",
        "governorate",
        "municipality",
    ]
    area_name: str | None
    total_recorded_features_gaza: int = Field(ge=0)
    selected_feature_count: int = Field(ge=0)
    results: list[
        DamageClassRecord
        | DamageCategoryRecord
        | GovernorateDamageRecord
        | MunicipalityDamageRecord
    ]
    limitations: list[str]


# ============================================================
# Road damage
# ============================================================


class RoadDamageRecord(ToolOutput):
    road_count: int = Field(ge=0)
    total_length_m: float = Field(ge=0)
    nearby_buildings: int = Field(ge=0)


class RoadTypeRecord(RoadDamageRecord):
    road_type: str | None


class RoadDamageCodeRecord(RoadDamageRecord):
    road_damage_code: float | None


class RoadDamageOutput(SpatialToolOutput):
    source: str
    distance_m: float = Field(gt=0)
    length_unit: str
    total_road_segments: int = Field(ge=0)
    total_road_length_m: float = Field(ge=0)
    total_nearby_buildings: int = Field(ge=0)
    by_road_type: list[RoadTypeRecord]
    by_damage_code: list[RoadDamageCodeRecord]
    limitations: list[str]


# ============================================================
# Spatial proximity
# ============================================================


class NearbyFeaturesOutput(SpatialToolOutput):
    source_layer: Literal["unep_debris_gaza"]
    target_layer: Literal[
        "critical_facility_points_gaza",
        "critical_facility_polygons_gaza",
        "unosat_roads_gaza",
        "unosat_buildings_gaza",
        "residential_areas_gaza",
    ]
    distance_m: float = Field(gt=0)
    total_target_features: int = Field(ge=0)
    matched_features: int = Field(ge=0)
    returned_features: int = Field(ge=0)
    results: list[dict[str, Any]]
    limitations: list[str]


# ============================================================
# Residential exposure
# ============================================================


class ResidentialDamageClassRecord(ToolOutput):
    damage_class: str
    count: int = Field(ge=0)
    percentage: float = Field(ge=0, le=100)


class ResidentialExposureSummary(ToolOutput):
    residential_layer: str
    buildings_layer: str
    total_residential_areas: int = Field(ge=0)
    total_residential_area_km2: float = Field(ge=0)
    total_unosat_damage_sites: int = Field(ge=0)
    exposed_damage_sites: int = Field(ge=0)
    residential_areas_with_exposure: int = Field(ge=0)
    damage_class_distribution: list[
        ResidentialDamageClassRecord
    ]


class ResidentialExposureRecord(ToolOutput):
    osm_id: str
    name: str | None
    area_km2: float = Field(ge=0)
    exposed_site_count: int = Field(ge=0)


class ResidentialExposureOutput(SpatialToolOutput):
    source: str
    osm_id: str | None
    summary: ResidentialExposureSummary
    returned_areas: int = Field(ge=0)
    results: list[ResidentialExposureRecord]
    limitations: list[str]


# ============================================================
# Population exposure
# ============================================================


class PopulationExposureSummary(ToolOutput):
    layer: str
    population_raster_crs: str
    zonal_method: Literal["pixel_center"]
    sensitivity_method: Literal["all_touched"]
    total_residential_zones: int = Field(ge=0)
    total_estimated_population: float = Field(ge=0)
    all_touched_total_estimated_population: float = Field(ge=0)


class PopulationExposureRecord(ToolOutput):
    osm_id: str
    name: str | None
    fclass: str | None
    estimated_population: float = Field(ge=0)
    valid_pixel_count: int = Field(ge=0)
    zero_population_pixel_count: int = Field(ge=0)
    nodata_pixel_count: int = Field(ge=0)
    all_touched_estimated_population: float = Field(ge=0)
    all_touched_valid_pixel_count: int = Field(ge=0)


class PopulationExposureOutput(SpatialToolOutput):
    source: str
    osm_id: str | None
    unit: str
    summary: PopulationExposureSummary
    returned_areas: int = Field(ge=0)
    results: list[PopulationExposureRecord]
    limitations: list[str]


# ============================================================
# Priority ranking
# ============================================================


class PriorityWeights(ToolOutput):
    building_damage: int = Field(ge=0, le=100)
    debris: int = Field(ge=0, le=100)
    population_exposure: int = Field(ge=0, le=100)
    critical_facilities_proximity: int = Field(ge=0, le=100)


class PriorityScoreScale(ToolOutput):
    minimum: Literal[0]
    maximum: Literal[100]


class PrioritySummary(ToolOutput):
    total_residential_areas: int = Field(ge=0)
    weights: PriorityWeights
    score_scale: PriorityScoreScale
    ranking_order: str
    average_priority_score: float = Field(ge=0, le=100)


class PriorityRecord(ToolOutput):
    osm_id: str
    name: str | None
    building_damage_score: float = Field(ge=0, le=100)
    debris_score: float = Field(ge=0, le=100)
    population_exposure_score: float = Field(ge=0, le=100)
    critical_facilities_proximity_score: float = Field(
        ge=0, le=100
    )
    final_priority_score: float = Field(ge=0, le=100)
    priority_rank: int = Field(ge=1)


class PriorityRankingOutput(SpatialToolOutput):
    source: str
    osm_id: str | None
    summary: PrioritySummary
    weights: PriorityWeights
    returned_areas: int = Field(ge=0)
    results: list[PriorityRecord]
    limitations: list[str]


class PopulationNearDebrisOutput(SpatialToolOutput):
    source: str
    layer: Literal["unep_debris_gaza"]
    distance_m: float = Field(gt=0)
    debris_cells: int = Field(ge=0)
    buffered_area_km2: float = Field(ge=0)
    estimated_population: float = Field(ge=0)
    valid_pixel_count: int = Field(ge=0)
    zero_population_pixel_count: int = Field(ge=0)
    nodata_pixel_count: int = Field(ge=0)
    all_touched_estimated_population: float = Field(ge=0)
    all_touched_valid_pixel_count: int = Field(ge=0)
    zonal_method: Literal["pixel_center"]
    sensitivity_method: Literal["all_touched"]
    unit: Literal["people"]
    limitations: list[str]


class ClusterFacilityRecord(ToolOutput):
    name: str | None
    facility_type: str | None
    facility_category: str | None
    distance_m: float = Field(ge=0)


class ClusterFacilitySummary(ToolOutput):
    total_clusters: int = Field(ge=0)
    total_facilities: int = Field(ge=0)
    clusters_with_nearby_facilities: int = Field(ge=0)
    clusters_without_nearby_facilities: int = Field(ge=0)
    distance_threshold_m: float = Field(gt=0)
    analysis_crs: Literal["EPSG:32636"]


class ClusterFacilityResult(ToolOutput):
    cluster_id: int = Field(ge=0)
    debris_cell_count: int = Field(ge=1)
    nearby_facilities_count: int = Field(ge=0)
    nearest_facility_distance_m: float | None = Field(ge=0)
    nearest_facility: ClusterFacilityRecord | None
    nearby_facilities: list[ClusterFacilityRecord]
    has_nearby_facilities: bool
    returned_facilities: int = Field(ge=0)
    facilities_truncated: bool


class ClusterFacilityProximityOutput(SpatialToolOutput):
    source: str
    algorithm: Literal["DBSCAN"]
    eps: float = Field(gt=0)
    min_samples: int = Field(ge=1)
    distance_m: float = Field(gt=0)
    cluster_id: int | None = Field(ge=0)
    summary: ClusterFacilitySummary
    total_cluster_facility_matches: int = Field(ge=0)
    returned_clusters: int = Field(ge=0)
    results: list[ClusterFacilityResult]
    limitations: list[str]


class LocalityPrioritySummary(ToolOutput):
    total_localities: int = Field(ge=0)
    localities_with_residential_areas: int = Field(ge=0)
    total_residential_areas: int = Field(ge=0)
    mapped_residential_areas: int = Field(ge=0)
    unmapped_residential_areas: int = Field(ge=0)
    population_year: int = Field(ge=2017, le=2026)
    mapping_method: Literal["Largest Area Overlap"]


class LocalityPriorityRecord(ToolOutput):
    locality_code: str
    name_en: str | None
    name_ar: str | None
    governorate_code: str
    residential_area_count: int = Field(ge=0)
    mean_priority_score: float | None = Field(ge=0, le=100)
    max_priority_score: float | None = Field(ge=0, le=100)
    highest_priority_rank: int | None = Field(ge=1)
    mean_overlap_pct: float | None = Field(ge=0, le=100)
    population: int | None = Field(ge=0)
    data_type: str | None
    has_priority_data: bool


class LocalityPriorityComparisonOutput(SpatialToolOutput):
    source: str
    locality_code: str | None
    population_year: int = Field(ge=2017, le=2026)
    include_unscored: bool
    summary: LocalityPrioritySummary
    weights: dict[str, float]
    score_scale: Literal["0-100"]
    returned_localities: int = Field(ge=0)
    results: list[LocalityPriorityRecord]
    limitations: list[str]
