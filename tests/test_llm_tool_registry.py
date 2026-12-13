
"""Tests for MCP tool registry construction."""

import pytest

from rubbleloop.llm.provider import ToolDefinition
from rubbleloop.llm.tool_registry import (
    build_tool_registry,
    get_tool_definitions,
)


def make_tool(name="get_debris_statistics"):
    return {
        "name": name,
        "description": "Return debris statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    }


def test_build_registry():
    registry = build_tool_registry([make_tool()])

    assert len(registry) == 1

    tool = registry["get_debris_statistics"]

    assert isinstance(tool, ToolDefinition)
    assert tool.name == "get_debris_statistics"
    assert tool.description == "Return debris statistics."
    assert tool.input_schema["type"] == "object"


def test_register_multiple_tools():
    registry = build_tool_registry([
        make_tool("get_debris_statistics"),
        make_tool("resolve_location"),
        make_tool("get_building_damage"),
    ])

    assert len(registry) == 3

    assert set(registry) == {
        "get_debris_statistics",
        "resolve_location",
        "get_building_damage",
    }


def test_empty_registry():
    assert build_tool_registry([]) == {}


def test_duplicate_tool_names():
    with pytest.raises(ValueError):
        build_tool_registry([
            make_tool(),
            make_tool(),
        ])


@pytest.mark.parametrize(
    "name",
    ["", "   ", None, 123],
)
def test_invalid_tool_name(name):
    with pytest.raises(ValueError):
        build_tool_registry([make_tool(name)])


@pytest.mark.parametrize(
    "description",
    ["", "   ", None, 123],
)
def test_invalid_tool_description(description):
    tool = make_tool()
    tool["description"] = description

    with pytest.raises(ValueError):
        build_tool_registry([tool])


@pytest.mark.parametrize(
    "schema",
    [
        None,
        [],
        "invalid",
        {},
        {"type": "string"},
        {"type": "array"},
    ],
)
def test_invalid_input_schema(schema):
    tool = make_tool()
    tool["inputSchema"] = schema

    with pytest.raises(ValueError):
        build_tool_registry([tool])


def test_missing_input_schema():
    tool = make_tool()
    del tool["inputSchema"]

    with pytest.raises(ValueError):
        build_tool_registry([tool])


def test_schema_is_copied():
    tool = make_tool()

    registry = build_tool_registry([tool])

    tool["inputSchema"]["properties"]["new_field"] = {
        "type": "string",
    }

    assert (
        registry["get_debris_statistics"]
        .input_schema["properties"]
        == {}
    )


def test_health_check_excluded_from_llm_tools():
    registry = build_tool_registry([
        make_tool("health_check"),
        make_tool("get_debris_statistics"),
        make_tool("resolve_location"),
    ])

    definitions = get_tool_definitions(registry)

    names = {tool.name for tool in definitions}

    assert "health_check" in registry
    assert "health_check" not in names

    assert names == {
        "get_debris_statistics",
        "resolve_location",
    }


def test_empty_tool_definitions():
    assert get_tool_definitions({}) == []


def test_only_health_check():
    registry = build_tool_registry([
        make_tool("health_check"),
    ])

    assert get_tool_definitions(registry) == []
