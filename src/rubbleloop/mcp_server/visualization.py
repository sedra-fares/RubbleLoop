"""Display hints for MCP-008 selections. No geometry reads or delivery logic."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DisplayModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class DisplayAttribute(DisplayModel):
    field: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    meaning: str = Field(pattern=r"\S")
    kind: Literal["continuous", "integer", "category", "text"]
    unit: str | None = Field(default=None, pattern=r"\S", exclude_if=lambda v: v is None)
    scale: Literal["0-100"] | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def check_measurement(self):
        numeric = self.kind in ("continuous", "integer")
        if numeric != (self.unit is not None):
            raise ValueError("Only numeric attributes require units.")
        if self.scale and self.unit != "score":
            raise ValueError("A score scale requires score units.")
        return self


class AreaProfile(DisplayModel):
    """Applies to each geographic reference individually."""

    scope: Literal["referenced_areas"] = "referenced_areas"
    geometry_types: list[Literal["Polygon", "MultiPolygon"]] = Field(
        default_factory=lambda: ["Polygon", "MultiPolygon"], min_length=1
    )
    crs: Literal["EPSG:4326"] = "EPSG:4326"
    extent_source: Literal["area_bbox"] = "area_bbox"


class LayerProfile(DisplayModel):
    layer_index: int = Field(ge=0)
    label: str = Field(pattern=r"\S")
    origin: Literal["raw", "derived"]
    geometry_types: list[Literal[
        "Point", "LineString", "MultiLineString", "Polygon", "MultiPolygon"
    ]] = Field(min_length=1)
    crs: Literal["EPSG:4326"] = "EPSG:4326"
    extent_source: Literal["feature_page_bounds"] = "feature_page_bounds"
    scope: Literal["returned_features"] = "returned_features"
    truncated: bool | None = Field(default=None, exclude_if=lambda v: v is None)
    attributes: list[DisplayAttribute] = Field(min_length=1)


MapProfile = LayerProfile | AreaProfile


def _attr(field, meaning, kind="category", unit=None, scale=None):
    return DisplayAttribute(field=field, meaning=meaning, kind=kind, unit=unit, scale=scale)


_POLYGONS = ["Polygon", "MultiPolygon"]
_LINES = ["LineString", "MultiLineString"]
_NAME = _attr("name", "Mapped name", "text")
_CLASS = _attr("fclass", "OSM feature class")
_FACILITY = _attr("facility_type", "Mapped facility type")
_PEOPLE = _attr("estimated_population", "Modeled population (pixel center)",
                "continuous", "people")

# Only properties of delivered features belong here. Tool summary fields
# (for example allocated debris on raw residential boundaries) do not.
_RAW = {
    "gaza_boundary": ("Gaza boundary", _POLYGONS, [_attr("adm1_name", "Area name", "text")]),
    "osm_roads_gaza": ("OSM roads", _LINES, [_CLASS, _NAME]),
    "osm_buildings_gaza": ("OSM buildings", _POLYGONS, [_CLASS, _NAME]),
    "residential_areas_gaza": ("Residential boundaries", _POLYGONS, [_CLASS, _NAME]),
    "critical_facility_points_gaza": ("Facility points", ["Point"], [_FACILITY, _NAME]),
    "critical_facility_polygons_gaza": ("Facility footprints", _POLYGONS, [_FACILITY, _NAME]),
    "unosat_buildings_gaza": ("UNOSAT damage sites", ["Point"], [
        _attr("Grouped_Damage_Classes", "Reported damage group"),
    ]),
    "unosat_roads_gaza": ("UNOSAT roads", _LINES, [_attr("RoadType", "Road type")]),
    "unep_debris_gaza": ("UNEP debris cells", _POLYGONS, [
        _attr("debris_0725", "July 2025 debris estimate", "continuous", "metric tonnes"),
    ]),
}
_DERIVED = {
    "road_damage_proximity": ("Road damage and building proximity", [
        _attr("road_type", "Road type"),
        _attr("road_damage_code", "Reported damage code"),
        _attr("road_length_m", "Geometry-derived road length", "continuous", "metres"),
        _attr("nearby_building_count", "Building assessment features within search radius",
              "integer", "records"),
    ]),
    "debris_hotspots": ("DBSCAN hotspots", [
        _attr("cell_count", "Cluster cells", "integer", "cells"),
        _attr("total_debris_tonnes", "Known debris total", "continuous", "metric tonnes"),
    ]),
    "residential_priority": ("Residential priority", [
        _attr("final_priority_score", "Relative priority", "continuous", "score", "0-100"),
        _attr("priority_rank", "Priority rank", "integer", "rank"),
    ]),
    "residential_population_exposure": ("Residential population estimates", [_PEOPLE]),
    "population_near_debris_exposure": ("Population in dissolved debris buffer", [
        _PEOPLE, _attr("buffered_area_km2", "Dissolved buffer area", "continuous", "km2"),
    ]),
}


def layer_profile(name: str, index: int, truncated: bool | None = None) -> LayerProfile | None:
    if name in _RAW:
        label, geometry, fields = _RAW[name]
        origin = "raw"
    elif name in _DERIVED:
        label, fields = _DERIVED[name]
        geometry = _LINES if name == "road_damage_proximity" else _POLYGONS
        origin = "derived"
    else:
        return None
    return LayerProfile(
        layer_index=index, label=label, origin=origin, geometry_types=geometry,
        attributes=fields, truncated=truncated,
    ).model_copy(deep=True)


def validate_profiles(profiles, areas, layers):
    seen = set()
    for profile in profiles:
        index = profile.layer_index if isinstance(profile, LayerProfile) else None
        if index in seen:
            raise ValueError("Only one profile per reference index or area group is allowed.")
        seen.add(index)
        if isinstance(profile, AreaProfile):
            if not areas:
                raise ValueError("Area profiles require geographic references.")
        elif profile.layer_index >= len(layers) or profile != layer_profile(
            layers[profile.layer_index].layer_name, profile.layer_index, profile.truncated
        ):
            raise ValueError("Profile does not match a supported layer reference.")
