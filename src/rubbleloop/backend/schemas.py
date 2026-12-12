"""Response schemas for RubbleLoop spatial APIs."""

from pydantic import BaseModel
from typing import Any, Literal


class LayerMetadata(BaseModel):
    layer_name: str
    crs: str | None
    geometry_type: str
    feature_count: int
    fields: list[str]
    field_types: dict[str, str]
    field_subtypes: dict[str, str]
    fid_column: str
    geometry_column: str
    source_identifier_fields: list[str]
    extent: list[float] | None

class GeoJSONFeatureCollection(BaseModel):
    type: Literal["FeatureCollection"]
    features: list[dict[str, Any]]
    layer_name: str
    feature_count: int
    matched_count: int
    truncated: bool

class PopulationMetadata(BaseModel):
    crs: str | None
    width: int
    height: int
    bounds: list[float]
    transform: list[float]
    nodata: float | None
    dtype: str

class GovernorateItem(BaseModel):
    governorate_code: str
    locality_count: int
    name_en: str | None = None
    name_ar: str | None = None


class LocalityItem(BaseModel):
    locality_code: str
    governorate_code: str
    name_ar: str | None
    name_en: str | None


class NeighborhoodItem(BaseModel):
    neighborhood_code: str
    name: str | None
    governorate_name: str | None

class AreaGeometryProperties(BaseModel):
    area_type: str
    area_code: str


class AreaGeometry(BaseModel):
    type: str = "Feature"
    properties: AreaGeometryProperties
    geometry: dict
    bbox: list[float]


class LocalityPopulation(BaseModel):
    locality_code: str
    year: int
    population: int
    data_type: str