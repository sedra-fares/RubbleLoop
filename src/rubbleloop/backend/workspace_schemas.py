"""Validated, additive API models for the Phase 5 spatial workspace."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

MAX_REFERENCE_IDS = 5000
MAX_PAGE_SIZE = 500

Identifier = Annotated[str, Field(min_length=1, max_length=256, pattern=r"\S")]
AreaType = Literal["governorate", "locality", "neighborhood"]


class WorkspaceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class GeographicBounds(WorkspaceModel):
    """WGS84 extent; a point may have a zero-width or height extent."""

    west: float = Field(ge=-180, le=180)
    south: float = Field(ge=-90, le=90)
    east: float = Field(ge=-180, le=180)
    north: float = Field(ge=-90, le=90)

    @model_validator(mode="after")
    def ordered(self):
        if self.west > self.east or self.south > self.north:
            raise ValueError("Geographic bounds must be ordered.")
        return self


class Geometry(WorkspaceModel):
    type: Literal[
        "Point", "MultiPoint", "LineString", "MultiLineString",
        "Polygon", "MultiPolygon", "GeometryCollection",
    ]
    coordinates: list[Any] | None = None
    geometries: list["Geometry"] | None = None

    @model_serializer(mode="wrap")
    def geojson(self, handler):
        payload = handler(self)
        payload.pop("coordinates" if self.type == "GeometryCollection" else "geometries", None)
        return payload

    @model_validator(mode="after")
    def valid_shape(self):
        # The geometry producer is responsible for topological validity.
        # Check structure and finite longitude/latitude coordinates here.
        from math import isfinite

        if self.type == "GeometryCollection":
            if self.geometries is None or self.coordinates is not None:
                raise ValueError("GeometryCollection requires geometries only.")
            return self
        if self.coordinates is None or self.geometries is not None:
            raise ValueError("Geometry requires coordinates only.")

        depth = {
            "Point": 0, "MultiPoint": 1, "LineString": 1,
            "MultiLineString": 2, "Polygon": 2, "MultiPolygon": 3,
        }[self.type]

        def check(values, level):
            if not isinstance(values, list) or not values:
                raise ValueError("Geometry coordinates must be nonempty arrays.")
            if level == 0:
                if len(values) != 2 or any(
                    type(v) not in (int, float) or not isfinite(v) for v in values
                ):
                    raise ValueError("Expected a finite 2D position.")
                if not (-180 <= values[0] <= 180 and -90 <= values[1] <= 90):
                    raise ValueError("Expected longitude/latitude in WGS84.")
            else:
                for item in values:
                    check(item, level - 1)

        check(self.coordinates, depth)
        return self


class GeoFeature(WorkspaceModel):
    type: Literal["Feature"] = "Feature"
    id: int | str
    properties: dict[str, Any]
    geometry: Geometry | None


class FeatureReferenceRequest(WorkspaceModel):
    layer_name: Identifier
    id_field: Identifier
    feature_ids: list[Identifier] = Field(min_length=1, max_length=MAX_REFERENCE_IDS)
    offset: int = Field(default=0, ge=0, le=MAX_REFERENCE_IDS)
    limit: int = Field(default=MAX_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)
    # Required explicitly for parameter-dependent derived layers.
    eps: float | None = Field(default=None, gt=0)
    min_samples: int | None = Field(default=None, ge=1)
    distance_m: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def unique_ids(self):
        if any(v != v.strip() for v in self.feature_ids):
            raise ValueError("Feature IDs must not have surrounding whitespace.")
        if len(self.feature_ids) != len(set(self.feature_ids)):
            raise ValueError("Feature IDs must be unique.")
        return self


class FeaturePage(WorkspaceModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    layer_name: str
    crs: Literal["EPSG:4326"] = "EPSG:4326"
    features: list[GeoFeature] = Field(max_length=MAX_PAGE_SIZE)
    feature_count: int = Field(ge=0)
    matched_count: int = Field(ge=0)
    truncated: bool
    offset: int = Field(ge=0)
    next_offset: int | None = Field(default=None, ge=1)
    missing_feature_ids: list[str] = Field(default_factory=list)
    bounds: GeographicBounds | None = None
    source_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_page(self):
        if self.feature_count != len(self.features):
            raise ValueError("Feature count must equal returned features.")
        if self.feature_count == 0 and self.offset < self.matched_count:
            raise ValueError("Nonempty remaining matches require a nonempty page.")
        if self.feature_count > max(0, self.matched_count - self.offset):
            raise ValueError("Page exceeds matched count.")
        more = self.offset + self.feature_count < self.matched_count
        if self.truncated != more or self.next_offset != (
            self.offset + self.feature_count if more else None
        ):
            raise ValueError("Inconsistent pagination metadata.")
        if not self.features and self.bounds is not None:
            raise ValueError("An empty page cannot have bounds.")
        return self


class DeliveryInstruction(WorkspaceModel):
    reference_index: int = Field(ge=0)
    status: Literal["ready", "unsupported"]
    endpoint: Literal["/areas/geometry", "/workspace/features"] | None = None
    method: Literal["GET", "POST"] | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def check_delivery(self):
        if self.status == "ready":
            if (self.endpoint, self.method) not in {
                ("/areas/geometry", "GET"), ("/workspace/features", "POST")
            } or self.reason is not None:
                raise ValueError("Ready delivery requires a registered route.")
        elif self.endpoint is not None or self.method is not None or not self.reason:
            raise ValueError("Unsupported delivery requires a reason, not a route.")
        return self


class DeliveryGroup(WorkspaceModel):
    analysis_id: str | None = None
    areas: list[DeliveryInstruction] = Field(default_factory=list)
    layers: list[DeliveryInstruction] = Field(default_factory=list)
    map_action: Literal["focus_results", "none"] = "none"
    source_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_actions(self):
        for instructions in (self.areas, self.layers):
            indices = [item.reference_index for item in instructions]
            if len(indices) != len(set(indices)):
                raise ValueError("Delivery indices must be unique.")
        expected = "focus_results" if any(
            item.status == "ready" for item in self.areas + self.layers
        ) else "none"
        if self.map_action != expected:
            raise ValueError("Map action must match supported delivery instructions.")
        return self


class WorkspaceDelivery(WorkspaceModel):
    schema_version: Literal["1.0"] = "1.0"
    groups: list[DeliveryGroup] = Field(min_length=1)


class OverviewMetric(WorkspaceModel):
    key: Identifier
    label: Identifier
    value: int | float | None
    unit: Identifier


class OverviewSection(WorkspaceModel):
    key: Identifier
    status: Literal["available", "unavailable", "failed"]
    metrics: list[OverviewMetric] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    message: str | None = None

    @model_validator(mode="after")
    def check_status(self):
        if self.status != "available" and (self.metrics or not self.message):
            raise ValueError("Unavailable metrics must not be substituted with zero.")
        return self


class OverviewResponse(WorkspaceModel):
    schema_version: Literal["1.0"] = "1.0"
    sections: list[OverviewSection]


class SourceMetadata(WorkspaceModel):
    id: Identifier
    name: str
    assessment_date: str | None = None
    date_kind: str | None = None
    source_url: str | None = None
    methodology: str
    units: list[str]
    limitations: list[str]
