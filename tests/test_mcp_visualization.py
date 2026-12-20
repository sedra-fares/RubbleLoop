"""MCP-009 display metadata and its boundary with geometry delivery."""

import pytest
from pydantic import ValidationError

from rubbleloop.backend.workspace_delivery import RAW_FIELDS, DERIVED_FIELDS
from rubbleloop.backend.workspace_schemas import FeatureReferenceRequest, GeographicBounds
from rubbleloop.llm.assistant_schemas import AssistantAnalysis, AssistantVisualization
from rubbleloop.llm.provider import ToolResult
from rubbleloop.llm.result_reduction import reduce_tool_result
from rubbleloop.mcp_server import schemas as s
from rubbleloop.mcp_server.spatial_output import spatial_result
from rubbleloop.mcp_server.visualization import (
    AreaProfile, DisplayAttribute, LayerProfile, layer_profile,
)


@pytest.mark.parametrize("layer,geometry,field,unit", [
    ("gaza_boundary", "Polygon", "adm1_name", None),
    ("osm_roads_gaza", "MultiLineString", "fclass", None),
    ("osm_buildings_gaza", "MultiPolygon", "fclass", None),
    ("residential_areas_gaza", "MultiPolygon", "name", None),
    ("critical_facility_points_gaza", "Point", "facility_type", None),
    ("critical_facility_polygons_gaza", "MultiPolygon", "facility_type", None),
    ("unosat_buildings_gaza", "Point", "Grouped_Damage_Classes", None),
    ("unosat_roads_gaza", "MultiLineString", "RoadType", None),
    ("unep_debris_gaza", "MultiPolygon", "debris_0725", "metric tonnes"),
    ("debris_hotspots", "Polygon", "total_debris_tonnes", "metric tonnes"),
    ("residential_population_exposure", "MultiPolygon", "estimated_population", "people"),
    ("population_near_debris_exposure", "MultiPolygon", "buffered_area_km2", "km2"),
    ("residential_priority", "MultiPolygon", "final_priority_score", "score"),
])
def test_supported_profiles(layer, geometry, field, unit):
    profile = layer_profile(layer, 0)
    assert profile.origin == ("raw" if layer in RAW_FIELDS else "derived")
    assert layer in RAW_FIELDS or layer in DERIVED_FIELDS
    assert geometry in profile.geometry_types
    assert profile.crs == "EPSG:4326"
    assert profile.extent_source == "feature_page_bounds"
    attr, = [a for a in profile.attributes if a.field == field]
    assert attr.unit == unit
    assert attr.scale == ("0-100" if unit == "score" else None)
    assert LayerProfile.model_validate_json(profile.model_dump_json()) == profile


@pytest.mark.parametrize("layer", ["unknown", "debris_clusters"])
def test_no_speculative_profile(layer):
    assert layer_profile(layer, 0) is None


def test_road_damage_profile_matches_derived_line_layer():
    profile = layer_profile("road_damage_proximity", 0)
    assert profile.geometry_types == ["LineString", "MultiLineString"]
    assert {attribute.field for attribute in profile.attributes} == {
        "road_type",
        "road_damage_code",
        "road_length_m",
        "nearby_building_count",
    }


@pytest.mark.parametrize("changes", [
    {"field": ""}, {"meaning": " "}, {"kind": "unknown"}, {"unit": None},
    {"unit": " "}, {"kind": "category"}, {"scale": "0-100"},
])
def test_invalid_attribute(changes):
    data = dict(field="cell_count", meaning="Cell count", kind="integer", unit="cells")
    with pytest.raises(ValidationError):
        DisplayAttribute(**{**data, **changes})


@pytest.mark.parametrize("changes", [
    {"geometry_types": ["Circle"]}, {"geometry_types": []}, {"layer_index": -1},
    {"attributes": []}, {"bounds": [0, 0, 1, 1]}, {"crs": "EPSG:32636"},
])
def test_invalid_profile(changes):
    data = layer_profile("debris_hotspots", 0).model_dump()
    with pytest.raises(ValidationError):
        LayerProfile.model_validate({**data, **changes})


@pytest.mark.parametrize("changes", [
    {"west": 3}, {"south": 3}, {"east": float("inf")}, {"north": float("nan")},
    {"west": -181}, {"north": 91},
])
def test_authoritative_page_bounds(changes):
    with pytest.raises(ValidationError):
        GeographicBounds(**{**dict(west=0, south=0, east=1, north=1), **changes})


def selection(ids):
    return spatial_result(s.FeaturesByAreaOutput, {
        "layer_name": "unep_debris_gaza", "area_type": "locality", "area_code": "001",
        "selection_method": "spatial_intersection", "total_layer_features": 7,
        "matched_features": 5, "returned_features": len(ids), "truncated": True,
        "results": [{"source_fid": key, "attributes": {"debris_0725": value}}
                    for key, value in zip(ids, [0, None])],
        "limitations": ["Whole cells"],
    })


def test_selection_scope_and_model_view():
    output = selection(["9", "31"])
    meta = output.spatial_metadata
    area, cells = meta.map_profiles
    assert area.extent_source == "area_bbox"
    assert cells.truncated and cells.scope == "returned_features"
    ref = meta.feature_refs[cells.layer_index]
    assert FeatureReferenceRequest(**ref.model_dump()).feature_ids == ["9", "31"]
    with pytest.raises(ValidationError):
        FeatureReferenceRequest(**ref.model_dump(), map_profiles=meta.map_profiles)
    assert [r.attributes["debris_0725"] for r in output.results] == [0, None]
    result = ToolResult("get_features_by_area", output.model_dump(mode="json"))
    reduced = reduce_tool_result(result)
    assert "map_profiles" not in reduced.result["spatial_metadata"]
    assert len(result.result["spatial_metadata"]["map_profiles"]) == 2


@pytest.mark.parametrize("ids", [[], ["nan"], ["1", "1"]])
def test_area_survives_without_usable_feature_ids(ids):
    meta = selection(ids).spatial_metadata
    assert meta.map_profiles == [AreaProfile()] and not meta.feature_refs


def test_metrics_and_legacy_serialization():
    metrics = [s.SpatialMetric(label="Debris", unit="metric tonnes", value=v) for v in (0, None)]
    meta = s.SpatialMetadata(analysis_type="summary", metrics=metrics)
    for obj in (meta, AssistantVisualization(metrics=metrics), AssistantAnalysis(
        analysis_id="a", status="available", tool_name="get_debris_statistics", metrics=metrics
    )):
        assert "map_profiles" not in obj.model_dump()
        assert [m.value for m in obj.metrics] == [0, None]


@pytest.mark.parametrize("status", ["ambiguous", "not_found"])
def test_unresolved_location(status):
    result = spatial_result(s.LocationResolutionOutput, dict(
        query="X", normalized_query="x", area_type=None, status=status,
        match_count=0, matches=[],
    ))
    assert result.spatial_metadata is None


@pytest.mark.parametrize("status", ["failed", "unavailable"])
def test_unavailable_profile_rejected(status):
    with pytest.raises(ValidationError):
        AssistantAnalysis(
            analysis_id="a", status=status, tool_name="get_debris_by_area",
            areas=[s.SpatialAreaReference(area_type="locality", area_code="1")],
            map_profiles=[AreaProfile()],
        )


@pytest.mark.parametrize("profile", [
    layer_profile("debris_hotspots", 0), layer_profile("unep_debris_gaza", 1),
])
def test_profile_must_match_reference(profile):
    payload = selection(["9"]).spatial_metadata.model_dump()
    with pytest.raises(ValidationError):
        s.SpatialMetadata.model_validate({**payload, "map_profiles": [profile]})



def test_partial_and_failed_evidence():
    from dataclasses import replace

    from rubbleloop.llm.assistant_service import AssistantService
    from rubbleloop.llm.multiple_analysis import collect_analysis_results
    from rubbleloop.llm.orchestrator import AssistantResult
    from rubbleloop.llm.provider import ToolCall
    from rubbleloop.llm.response_validation import ResponseValidation

    payload = selection(["9", "31"]).model_dump(mode="json")
    calls = (ToolCall("get_features_by_area", {}), ToolCall("get_road_damage", {}))
    results = (ToolResult(calls[0].name, payload), ToolResult(calls[1].name, payload, is_error=True))
    result = AssistantResult(
        question="Compare", answer="Partial", model="mock", provider="mock", rounds=1,
        tool_calls=calls, tool_results=results, analyses=collect_analysis_results(calls, results),
        validation=ResponseValidation(
            is_valid=True, has_evidence=True, requires_clarification=False,
        ),
    )
    available, failed = AssistantService._build_analyses(result)
    view = AssistantService._build_visualization(result)
    assert available.map_profiles == view.map_profiles == selection(["9", "31"]).spatial_metadata.map_profiles
    assert failed.status == "failed" and not failed.map_profiles
    only_failure = replace(result, tool_results=results[1:], tool_calls=calls[1:], analyses=result.analyses[1:])
    assert AssistantService._build_visualization(only_failure) is None
    chat = replace(result, tool_results=(), tool_calls=(), analyses=(),
                   validation=replace(result.validation, has_evidence=False))
    assert AssistantService._build_visualization(chat) is None
    assert AssistantService._build_analyses(chat) == []


@pytest.mark.parametrize("second_state,expected", [(True, True), (False, None), (None, None)])
def test_duplicate_reference_remapping(second_state, expected):
    from rubbleloop.llm.assistant_service import AssistantService
    from rubbleloop.llm.multiple_analysis import collect_analysis_results
    from rubbleloop.llm.orchestrator import AssistantResult
    from rubbleloop.llm.provider import ToolCall
    from rubbleloop.llm.response_validation import ResponseValidation

    first = selection(["9"]).model_dump(mode="json")
    other = selection(["31"]).model_dump(mode="json")
    repeat = selection(["9"]).model_dump(mode="json")
    if second_state is False:
        repeat.update(matched_features=1, truncated=False)
    repeat["spatial_metadata"]["map_profiles"][1]["truncated"] = second_state
    results = tuple(ToolResult("get_features_by_area", payload, str(i))
                    for i, payload in enumerate([first, other, repeat]))
    calls = tuple(ToolCall(r.name, {}, r.call_id) for r in results)
    result = AssistantResult(
        question="Compare", answer="Synthetic", model="mock", provider="mock", rounds=1,
        tool_calls=calls, tool_results=results, analyses=collect_analysis_results(calls, results),
        validation=ResponseValidation(is_valid=True, has_evidence=True, requires_clarification=False),
    )
    view = AssistantService._build_visualization(result)
    assert [r.feature_ids for r in view.layers] == [["9"], ["31"]]
    area, merged, distinct = view.map_profiles
    assert area == AreaProfile()
    assert merged == layer_profile("unep_debris_gaza", 0, expected)
    assert distinct == layer_profile("unep_debris_gaza", 1, True)
    assert ("truncated" in merged.model_dump()) == (expected is not None)
    analyses = AssistantService._build_analyses(result)
    assert [a.map_profiles[1].layer_index for a in analyses] == [0, 0, 0]
    assert [a.map_profiles[1].truncated for a in analyses] == [True, True, second_state]


@pytest.mark.parametrize("case", ["duplicate", "property", "unit", "orphan_area"])
def test_reject_inconsistent_profiles(case):
    data = selection(["9"]).spatial_metadata.model_dump()
    profile = data["map_profiles"][1]
    if case == "duplicate":
        data["map_profiles"].append({**profile, "truncated": False})
    elif case == "orphan_area":
        data["areas"] = []
    else:
        attr = profile["attributes"][0]
        attr["field" if case == "property" else "unit"] = "unsupported"
    with pytest.raises(ValidationError):
        s.SpatialMetadata.model_validate(data)
