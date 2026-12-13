
"""Tests for Gemini function declaration conversion."""

from google.genai import types

from rubbleloop.llm.provider import ToolDefinition
from rubbleloop.llm.gemini_tools import (
    build_function_declarations,
    build_gemini_tools,
)


def make_tool(name="resolve_location"):
    return ToolDefinition(
        name=name,
        description="Resolve a geographic location.",
        input_schema={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "minLength": 1,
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
                    "default": None,
                },
            },
            "required": ["name"],
        },
    )


def test_build_function_declaration():
    declarations = build_function_declarations([
        make_tool(),
    ])

    assert len(declarations) == 1

    declaration = declarations[0]

    assert isinstance(
        declaration,
        types.FunctionDeclaration,
    )

    assert declaration.name == "resolve_location"
    assert (
        declaration.description
        == "Resolve a geographic location."
    )


def test_preserve_complete_input_schema():
    tool = make_tool()

    declaration = build_function_declarations([
        tool,
    ])[0]

    assert (
        declaration.parameters_json_schema
        == tool.input_schema
    )


def test_preserve_required_arguments():
    declaration = build_function_declarations([
        make_tool(),
    ])[0]

    schema = declaration.parameters_json_schema

    assert schema["required"] == ["name"]


def test_preserve_optional_arguments():
    declaration = build_function_declarations([
        make_tool(),
    ])[0]

    schema = declaration.parameters_json_schema

    assert "area_type" in schema["properties"]
    assert "area_type" not in schema["required"]

    assert (
        schema["properties"]["area_type"]["default"]
        is None
    )


def test_preserve_enum_values():
    declaration = build_function_declarations([
        make_tool(),
    ])[0]

    schema = declaration.parameters_json_schema

    enum_values = (
        schema["properties"]["area_type"]
        ["anyOf"][0]["enum"]
    )

    assert enum_values == [
        "governorate",
        "locality",
        "neighborhood",
    ]


def test_preserve_validation_constraints():
    declaration = build_function_declarations([
        make_tool(),
    ])[0]

    schema = declaration.parameters_json_schema

    assert (
        schema["properties"]["name"]["minLength"]
        == 1
    )


def test_multiple_function_declarations():
    declarations = build_function_declarations([
        make_tool("resolve_location"),
        make_tool("get_debris_by_area"),
        make_tool("get_building_damage"),
    ])

    assert len(declarations) == 3

    assert [item.name for item in declarations] == [
        "resolve_location",
        "get_debris_by_area",
        "get_building_damage",
    ]


def test_empty_function_declarations():
    assert build_function_declarations([]) == []


def test_tool_without_arguments():
    tool = ToolDefinition(
        name="get_debris_statistics",
        description="Return Gaza-wide debris statistics.",
        input_schema={
            "type": "object",
            "properties": {},
        },
    )

    declaration = build_function_declarations([
        tool,
    ])[0]

    assert declaration.parameters_json_schema == {
        "type": "object",
        "properties": {},
    }


def test_schema_is_copied():
    tool = make_tool()

    declaration = build_function_declarations([
        tool,
    ])[0]

    declaration.parameters_json_schema[
        "properties"
    ]["name"]["minLength"] = 99

    assert (
        tool.input_schema["properties"]["name"]
        ["minLength"]
        == 1
    )


def test_build_gemini_tool_group():
    tools = build_gemini_tools([
        make_tool(),
    ])

    assert len(tools) == 1

    assert isinstance(tools[0], types.Tool)

    assert len(tools[0].function_declarations) == 1

    assert (
        tools[0].function_declarations[0].name
        == "resolve_location"
    )


def test_multiple_functions_in_single_group():
    tools = build_gemini_tools([
        make_tool("resolve_location"),
        make_tool("get_debris_by_area"),
        make_tool("get_building_damage"),
    ])

    assert len(tools) == 1

    assert len(tools[0].function_declarations) == 3


def test_empty_gemini_tools():
    assert build_gemini_tools([]) == []
