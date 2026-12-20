
"""Tests for MCP result reduction."""

from copy import deepcopy

import pytest

from rubbleloop.llm.provider import ToolResult
from rubbleloop.llm.result_reduction import reduce_tool_result


def make_result(payload, name="get_debris_by_area"):
    return ToolResult(
        name=name,
        result=payload,
        call_id="test-call",
    )


def test_small_result_unchanged():
    original = make_result({
        "total_debris_tonnes": 100,
        "unit": "metric tonnes",
    })

    reduced = reduce_tool_result(original)

    assert reduced == original


def test_tool_metadata_preserved():
    original = make_result({"value": 100})

    reduced = reduce_tool_result(original)

    assert reduced.name == original.name
    assert reduced.call_id == original.call_id
    assert reduced.is_error is False


def test_error_result_preserved():
    original = ToolResult(
        name="get_debris_by_area",
        result={"error": "Execution failed"},
        call_id="error-call",
        is_error=True,
    )

    assert reduce_tool_result(original) == original


@pytest.mark.parametrize(
    "max_records",
    [0, -1, 1.5, True, "10", None],
)
def test_invalid_record_limit(max_records):
    with pytest.raises(ValueError):
        reduce_tool_result(
            make_result({}),
            max_records=max_records,
        )


@pytest.mark.parametrize(
    "field",
    [
        "geometry",
        "coordinates",
        "geometry_wkt",
        "geometry_wkb",
    ],
)
def test_geometry_fields_removed(field):
    original = make_result({
        field: "large geometry payload",
        "area_code": "24552790",
    })

    reduced = reduce_tool_result(original)

    assert field not in reduced.result
    assert reduced.result["area_code"] == "24552790"
    assert "llm_reduction_notes" in reduced.result


def test_nested_geometry_removed():
    original = make_result({
        "results": [
            {
                "area_code": "123",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [],
                },
            }
        ],
    })

    reduced = reduce_tool_result(original)

    assert reduced.result["results"] == [
        {"area_code": "123"}
    ]


def test_default_record_limit():
    original = make_result({
        "results": [
            {"id": index}
            for index in range(50)
        ],
    })

    reduced = reduce_tool_result(original)

    assert len(reduced.result["results"]) == 20
    assert reduced.result["llm_record_count"] == 20
    assert reduced.result["llm_original_record_count"] == 50
    assert reduced.result["llm_records_truncated"] is True


def test_large_feature_references_are_reduced_only_for_llm_view():
    original = make_result({
        "spatial_metadata": {
            "feature_refs": [
                {
                    "layer_name": "road_damage_proximity",
                    "feature_ids": [str(index) for index in range(5000)],
                }
            ],
            "map_profiles": [],
        },
    })

    reduced = reduce_tool_result(original)

    assert len(reduced.result["spatial_metadata"]["feature_refs"][0]["feature_ids"]) == 20
    assert len(original.result["spatial_metadata"]["feature_refs"][0]["feature_ids"]) == 5000
    assert any(
        "Only 20 of 5000 spatial feature identifiers" in note
        for note in reduced.result["llm_reduction_notes"]
    )


def test_custom_record_limit():
    original = make_result({
        "results": list(range(30)),
    })

    reduced = reduce_tool_result(
        original,
        max_records=5,
    )

    assert reduced.result["results"] == list(range(5))


def test_record_order_preserved():
    original = make_result({
        "results": [9, 7, 5, 3, 1],
    })

    reduced = reduce_tool_result(
        original,
        max_records=3,
    )

    assert reduced.result["results"] == [9, 7, 5]


@pytest.mark.parametrize("count", [0, 5, 20])
def test_no_unnecessary_truncation(count):
    original = make_result({
        "results": list(range(count)),
    })

    reduced = reduce_tool_result(original)

    assert reduced.result == original.result
    assert "llm_records_truncated" not in reduced.result


def test_summary_and_limitations_preserved():
    original = make_result({
        "summary": {
            "total_debris_tonnes": 5000,
        },
        "unit": "metric tonnes",
        "source": "UNEP July 2025",
        "limitations": [
            "Unknown quantities are excluded."
        ],
        "returned_areas": 50,
        "results": list(range(50)),
    })

    reduced = reduce_tool_result(original)

    for field in (
        "summary",
        "unit",
        "source",
        "limitations",
        "returned_areas",
    ):
        assert (
            reduced.result[field]
            == original.result[field]
        )


def test_feature_attributes_reduced():
    original = make_result(
        {
            "results": [
                {
                    "source_fid": 10,
                    "attributes": {
                        "osm_id": "12345",
                        "name": "Example",
                        "OBJECTID": 8066,
                        "Municipality": "Jabalya",
                        "unnecessary_field": "large value",
                    },
                }
            ],
        },
        name="get_features_by_area",
    )

    reduced = reduce_tool_result(original)
    record = reduced.result["results"][0]

    assert record["source_fid"] == 10

    assert record["attributes"] == {
        "osm_id": "12345",
        "name": "Example",
        "OBJECTID": 8066,
        "Municipality": "Jabalya",
    }

    assert record["attributes_reduced"] is True


def test_non_feature_attributes_preserved():
    original = make_result({
        "results": [
            {
                "attributes": {
                    "custom_field": 100,
                }
            }
        ],
    })

    reduced = reduce_tool_result(original)

    assert reduced.result == original.result


def test_original_result_not_modified():
    original = make_result({
        "geometry": {"coordinates": [1, 2]},
        "results": list(range(50)),
    })

    snapshot = deepcopy(original.result)

    reduce_tool_result(original)

    assert original.result == snapshot


def test_reduced_result_is_independent():
    original = make_result({
        "summary": {"total": 100},
    })

    reduced = reduce_tool_result(original)

    reduced.result["summary"]["total"] = 999

    assert original.result["summary"]["total"] == 100


def test_combined_geometry_and_record_reduction():
    original = make_result({
        "results": [
            {
                "id": index,
                "geometry": {
                    "coordinates": [1, 2],
                },
            }
            for index in range(30)
        ],
    })

    reduced = reduce_tool_result(
        original,
        max_records=10,
    )

    assert len(reduced.result["results"]) == 10

    assert all(
        "geometry" not in record
        for record in reduced.result["results"]
    )

    assert len(
        reduced.result["llm_reduction_notes"]
    ) == 2
