
"""Tests for geographic identifier provenance."""

import pytest

from rubbleloop.llm.geographic_provenance import (
    GeographicProvenance,
)
from rubbleloop.llm.provider import ToolCall, ToolResult
from rubbleloop.llm.tool_validation import ToolValidationError


def resolved_result(
    area_type="locality",
    area_code="24552790",
):
    return ToolResult(
        name="resolve_location",
        result={
            "status": "resolved",
            "matches": [
                {
                    "area_type": area_type,
                    "area_code": area_code,
                }
            ],
        },
    )


def test_initially_empty():
    provenance = GeographicProvenance()

    assert provenance.verified_areas == frozenset()


def test_register_verified_location():
    provenance = GeographicProvenance()
    provenance.register_result(resolved_result())

    assert provenance.is_verified(
        "locality", "24552790"
    )


@pytest.mark.parametrize(
    "area_type,area_code",
    [
        ("locality", "24552790"),
        ("neighborhood", "255031"),
        ("governorate", "2455"),
    ],
)
def test_supported_area_types(area_type, area_code):
    provenance = GeographicProvenance()

    provenance.register_result(
        resolved_result(area_type, area_code)
    )

    assert provenance.is_verified(
        area_type, area_code
    )


@pytest.mark.parametrize(
    "status",
    ["ambiguous", "not_found", "unknown"],
)
def test_unresolved_locations_not_registered(status):
    provenance = GeographicProvenance()

    provenance.register_result(
        ToolResult(
            name="resolve_location",
            result={
                "status": status,
                "matches": [
                    {
                        "area_type": "locality",
                        "area_code": "24552790",
                    }
                ],
            },
        )
    )

    assert not provenance.verified_areas


def test_failed_resolution_not_registered():
    provenance = GeographicProvenance()

    provenance.register_result(
        ToolResult(
            name="resolve_location",
            result=resolved_result().result,
            is_error=True,
        )
    )

    assert not provenance.verified_areas


def test_unrelated_tool_not_registered():
    provenance = GeographicProvenance()

    provenance.register_result(
        ToolResult(
            name="get_debris_by_area",
            result=resolved_result().result,
        )
    )

    assert not provenance.verified_areas


@pytest.mark.parametrize(
    "matches",
    [
        None,
        [],
        "invalid",
        [None],
        [{}],
        [{"area_type": "locality"}],
        [{"area_type": "invalid", "area_code": "123"}],
        [{"area_type": "locality", "area_code": ""}],
        [{"area_type": "locality", "area_code": 123}],
        [
            {
                "area_type": "locality",
                "area_code": "123",
            },
            {
                "area_type": "locality",
                "area_code": "456",
            },
        ],
    ],
)
def test_invalid_resolution_matches(matches):
    provenance = GeographicProvenance()

    provenance.register_result(
        ToolResult(
            name="resolve_location",
            result={
                "status": "resolved",
                "matches": matches,
            },
        )
    )

    assert not provenance.verified_areas


@pytest.mark.parametrize(
    "tool_name",
    [
        "get_debris_by_area",
        "get_features_by_area",
        "get_area_relationships",
        "get_area_geometry",
    ],
)
def test_verified_area_call_allowed(tool_name):
    provenance = GeographicProvenance()
    provenance.register_result(resolved_result())

    provenance.validate_call(
        ToolCall(
            name=tool_name,
            arguments={
                "area_type": "locality",
                "area_code": "24552790",
            },
        )
    )


@pytest.mark.parametrize(
    "tool_name",
    [
        "get_debris_by_area",
        "get_features_by_area",
        "get_area_relationships",
        "get_area_geometry",
    ],
)
def test_unverified_area_call_rejected(tool_name):
    provenance = GeographicProvenance()

    with pytest.raises(ToolValidationError):
        provenance.validate_call(
            ToolCall(
                name=tool_name,
                arguments={
                    "area_type": "locality",
                    "area_code": "99999999",
                },
            )
        )


@pytest.mark.parametrize(
    "tool_name",
    [
        "get_locality_population",
        "get_locality_priority_comparison",
    ],
)
def test_verified_locality_call_allowed(tool_name):
    provenance = GeographicProvenance()
    provenance.register_result(resolved_result())

    provenance.validate_call(
        ToolCall(
            name=tool_name,
            arguments={
                "locality_code": "24552790",
            },
        )
    )


@pytest.mark.parametrize(
    "tool_name",
    [
        "get_locality_population",
        "get_locality_priority_comparison",
    ],
)
def test_unverified_locality_call_rejected(tool_name):
    provenance = GeographicProvenance()

    with pytest.raises(ToolValidationError):
        provenance.validate_call(
            ToolCall(
                name=tool_name,
                arguments={
                    "locality_code": "99999999",
                },
            )
        )


def test_area_type_must_match():
    provenance = GeographicProvenance()
    provenance.register_result(resolved_result())

    with pytest.raises(ToolValidationError):
        provenance.validate_call(
            ToolCall(
                name="get_area_geometry",
                arguments={
                    "area_type": "neighborhood",
                    "area_code": "24552790",
                },
            )
        )


@pytest.mark.parametrize(
    "arguments",
    [
        {"area_code": "123"},
        {"area_type": "invalid", "area_code": "123"},
        {"area_type": "locality", "area_code": ""},
        {"area_type": "locality", "area_code": 123},
    ],
)
def test_invalid_geographic_arguments(arguments):
    provenance = GeographicProvenance()

    with pytest.raises(ToolValidationError):
        provenance.validate_call(
            ToolCall(
                name="get_area_geometry",
                arguments=arguments,
            )
        )


def test_aggregate_debris_query_allowed():
    provenance = GeographicProvenance()

    provenance.validate_call(
        ToolCall(
            name="get_debris_by_area",
            arguments={
                "area_type": "locality",
                "limit": 5,
            },
        )
    )


def test_aggregate_priority_query_allowed():
    provenance = GeographicProvenance()

    provenance.validate_call(
        ToolCall(
            name="get_locality_priority_comparison",
            arguments={"limit": 10},
        )
    )


def test_non_geographic_tool_allowed():
    provenance = GeographicProvenance()

    provenance.validate_call(
        ToolCall(
            name="get_debris_statistics",
            arguments={},
        )
    )


def test_multiple_verified_locations():
    provenance = GeographicProvenance()

    provenance.register_result(
        resolved_result("locality", "24552790")
    )

    provenance.register_result(
        resolved_result("locality", "24602825")
    )

    assert len(provenance.verified_areas) == 2


def test_duplicate_registration():
    provenance = GeographicProvenance()

    provenance.register_result(resolved_result())
    provenance.register_result(resolved_result())

    assert len(provenance.verified_areas) == 1


def test_clear_verified_locations():
    provenance = GeographicProvenance()
    provenance.register_result(resolved_result())

    provenance.clear()

    assert not provenance.verified_areas
