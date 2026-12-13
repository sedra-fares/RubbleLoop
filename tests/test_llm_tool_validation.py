
"""Tests for LLM-generated tool argument validation."""

import pytest

from rubbleloop.llm.provider import ToolCall
from rubbleloop.llm.tool_registry import build_tool_registry
from rubbleloop.llm.tool_validation import (
    ToolValidationError,
    validate_tool_call,
)


@pytest.fixture
def registry():
    return build_tool_registry([
        {
            "name": "resolve_location",
            "description": "Resolve a geographic location.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "minLength": 1,
                        "pattern": r"\S",
                    },
                    "area_type": {
                        "anyOf": [
                            {
                                "type": "string",
                                "enum": [
                                    "governorate",
                                    "locality",
                                    "neighborhood",
                                ],
                            },
                            {"type": "null"},
                        ],
                    },
                },
                "required": ["name"],
            },
        },
        {
            "name": "get_debris_by_area",
            "description": "Return debris quantities by area.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "area_type": {
                        "type": "string",
                        "enum": [
                            "locality",
                            "neighborhood",
                        ],
                    },
                    "area_code": {
                        "type": "string",
                        "minLength": 1,
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 193,
                    },
                },
                "required": ["area_type"],
            },
        },
        {
            "name": "get_population_near_debris",
            "description": "Estimate population near debris.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "distance_m": {
                        "type": "number",
                        "exclusiveMinimum": 0,
                    },
                },
            },
        },
        {
            "name": "get_debris_statistics",
            "description": "Return Gaza-wide debris statistics.",
            "inputSchema": {
                "type": "object",
                "properties": {},
            },
        },
        {
            "name": "health_check",
            "description": "Check MCP server health.",
            "inputSchema": {
                "type": "object",
                "properties": {},
            },
        },
    ])


@pytest.mark.parametrize(
    "name, arguments",
    [
        (
            "resolve_location",
            {"name": "Jabalia"},
        ),
        (
            "resolve_location",
            {"name": "جباليا"},
        ),
        (
            "resolve_location",
            {
                "name": "Gaza",
                "area_type": "governorate",
            },
        ),
        (
            "resolve_location",
            {
                "name": "Gaza",
                "area_type": None,
            },
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "area_code": "24552790",
            },
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "neighborhood",
                "limit": 193,
            },
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "limit": 1,
            },
        ),
        (
            "get_population_near_debris",
            {"distance_m": 100},
        ),
        (
            "get_population_near_debris",
            {"distance_m": 250.5},
        ),
        (
            "get_debris_statistics",
            {},
        ),
    ],
)
def test_valid_tool_arguments(
    registry,
    name,
    arguments,
):
    call = ToolCall(
        name=name,
        arguments=arguments,
    )

    validated = validate_tool_call(
        call,
        registry,
    )

    assert validated == arguments


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("unknown_tool", {}),
        ("health_check", {}),
        ("", {}),
        ("   ", {}),
        (None, {}),
        (123, {}),
        ("resolve_location", {}),
        ("resolve_location", {"name": ""}),
        ("resolve_location", {"name": "   "}),
        ("resolve_location", {"name": 123}),
        ("resolve_location", {"name": None}),
        (
            "resolve_location",
            {
                "name": "Gaza",
                "area_type": "country",
            },
        ),
        (
            "resolve_location",
            {
                "name": "Gaza",
                "unexpected": True,
            },
        ),
        (
            "get_debris_by_area",
            {},
        ),
        (
            "get_debris_by_area",
            {"area_type": "governorate"},
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "limit": 0,
            },
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "limit": 194,
            },
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "limit": "10",
            },
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "limit": 2.5,
            },
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "limit": True,
            },
        ),
        (
            "get_debris_by_area",
            {
                "area_type": "locality",
                "area_code": 24552790,
            },
        ),
        (
            "get_population_near_debris",
            {"distance_m": -100},
        ),
        (
            "get_population_near_debris",
            {"distance_m": 0},
        ),
        (
            "get_population_near_debris",
            {"distance_m": "100"},
        ),
        (
            "get_population_near_debris",
            {"distance_m": float("nan")},
        ),
        (
            "get_population_near_debris",
            {"distance_m": float("inf")},
        ),
        (
            "get_population_near_debris",
            {"distance_m": float("-inf")},
        ),
        (
            "get_debris_statistics",
            {"unexpected": True},
        ),
        ("resolve_location", None),
        ("resolve_location", []),
        ("resolve_location", "Jabalia"),
    ],
)
def test_invalid_tool_arguments(
    registry,
    name,
    arguments,
):
    call = ToolCall(
        name=name,
        arguments=arguments,
    )

    with pytest.raises(ToolValidationError):
        validate_tool_call(
            call,
            registry,
        )


def test_validated_arguments_are_copied(registry):
    arguments = {"name": "Jabalia"}

    call = ToolCall(
        name="resolve_location",
        arguments=arguments,
    )

    validated = validate_tool_call(
        call,
        registry,
    )

    validated["name"] = "Gaza"

    assert call.arguments["name"] == "Jabalia"


def test_original_schema_is_not_modified(registry):
    call = ToolCall(
        name="resolve_location",
        arguments={"name": "Jabalia"},
    )

    validate_tool_call(call, registry)

    schema = registry[
        "resolve_location"
    ].input_schema

    assert "additionalProperties" not in schema


def test_validation_error_contains_tool_name(registry):
    call = ToolCall(
        name="resolve_location",
        arguments={"name": 123},
    )

    with pytest.raises(ToolValidationError) as exc:
        validate_tool_call(call, registry)

    assert "resolve_location" in str(exc.value)


def test_validation_error_contains_argument_name(registry):
    call = ToolCall(
        name="get_population_near_debris",
        arguments={"distance_m": -100},
    )

    with pytest.raises(ToolValidationError) as exc:
        validate_tool_call(call, registry)

    assert "distance_m" in str(exc.value)


def test_non_serializable_argument(registry):
    call = ToolCall(
        name="resolve_location",
        arguments={"name": object()},
    )

    with pytest.raises(ToolValidationError):
        validate_tool_call(call, registry)
