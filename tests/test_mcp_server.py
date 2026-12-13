
"""Tests for the RubbleLoop MCP server."""

import asyncio
import json
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.mcpserver import MCPServer

from rubbleloop.mcp_server.server import health_check, mcp


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_mcp_server_initialization():
    assert isinstance(mcp, MCPServer)


def test_health_check():
    result = health_check()

    assert result["status"] == "ok"
    assert result["service"] == "RubbleLoop MCP Server"


async def _check_mcp_protocol():
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "rubbleloop.mcp_server.server"],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(
            read,
            write,
            read_timeout_seconds=15.0,
        ) as session:

            initialization = await session.initialize()
            assert initialization is not None

            tools = await session.list_tools()
            tool_names = [tool.name for tool in tools.tools]

            assert "health_check" in tool_names
            assert "get_debris_statistics" in tool_names
            assert "get_debris_by_area" in tool_names
            assert "get_building_damage" in tool_names
            assert "get_debris_clusters" in tool_names
            assert "find_nearby_features" in tool_names
            assert "get_road_damage" in tool_names
            assert "get_residential_exposure" in tool_names
            assert "get_population_exposure" in tool_names
            assert "get_priority_ranking" in tool_names
            assert "resolve_location" in tool_names
            assert "get_locality_population" in tool_names
            assert "get_area_relationships" in tool_names
            assert "get_area_geometry" in tool_names
            assert "get_features_by_area" in tool_names
            assert "get_residential_debris_exposure" in tool_names
            assert "get_population_near_debris" in tool_names
            assert "get_cluster_facility_proximity" in tool_names
            assert "get_locality_priority_comparison" in tool_names
            assert len(tool_names) == 19

            result = await session.call_tool(
                "health_check",
                arguments={},
            )

            assert result.is_error is not True

            assert result.structured_content == {
                "status": "ok",
                "service": "RubbleLoop MCP Server",
            }


def test_mcp_protocol():
    asyncio.run(
        asyncio.wait_for(
            _check_mcp_protocol(),
            timeout=30,
        )
    )


async def _check_spatial_tool_execution():
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "rubbleloop.mcp_server.server"],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(
            read,
            write,
            read_timeout_seconds=120.0,
        ) as session:

            await session.initialize()

            calls = [
                ("get_debris_statistics", {}),
                (
                    "get_debris_by_area",
                    {"area_type": "locality", "limit": 3},
                ),
                ("get_building_damage", {}),
                ("get_debris_clusters", {"limit": 3}),
                (
                    "find_nearby_features",
                    {
                        "target_layer": "critical_facility_points_gaza",
                        "distance_m": 500,
                        "limit": 3,
                    },
                ),
                (
    "get_locality_priority_comparison",
    {"limit": 3},
),
(
    "get_locality_priority_comparison",
    {"locality_code": "24552681"},
),
                ("get_road_damage", {"distance_m": 100}),
                ("get_residential_exposure", {"limit": 3}),
                ("get_population_exposure", {"limit": 3}),
                ("get_priority_ranking", {"limit": 3}),
                ("get_residential_debris_exposure", {"limit": 3}),
                ("get_population_near_debris", {"distance_m": 100}),
                (
    "get_cluster_facility_proximity",
    {
        "distance_m": 1000,
        "limit": 3,
        "facility_limit": 3,
    },
),
            ]

            for tool_name, arguments in calls:
                result = await session.call_tool(
                    tool_name,
                    arguments=arguments,
                )

                assert result.is_error is not True, (
                    f"{tool_name} failed: {result.content}"
                )

                # Handle structured and JSON text responses.
                payload = result.structured_content

                if payload is None:
                    text_blocks = [
                        block.text
                        for block in result.content
                        if block.type == "text"
                    ]

                    assert text_blocks, (
                        f"{tool_name} returned no text content"
                    )

                    payload = json.loads("\n".join(text_blocks))

                assert isinstance(payload, dict), (
                    f"{tool_name} returned an invalid response"
                )

                assert payload, (
                    f"{tool_name} returned an empty response"
                )

                # Verify strict JSON compatibility.
                json.dumps(payload, allow_nan=False)

                print(f"{tool_name}: PASS")


def test_spatial_tool_execution():
    required_files = [
        "data/processed/rubble_loop.gpkg",
        "data/processed/worldpop_gaza_2025.tif",
        "data/outputs/supplementary/gaza_localities.gpkg",
        "data/outputs/supplementary/gaza_neighborhoods.gpkg",
        "data/outputs/supplementary/pcbs_population_by_locality.csv",
"data/outputs/supplementary/neighborhood_locality_intersections.csv",
    ]

    missing = [
        path for path in required_files
        if not (PROJECT_ROOT / path).is_file()
    ]

    if missing:
        pytest.skip(
            "Processed data unavailable: "
            + ", ".join(missing)
        )

    asyncio.run(
        asyncio.wait_for(
            _check_spatial_tool_execution(),
            timeout=300,
        )
    )

async def _check_geographic_tool_execution():
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "rubbleloop.mcp_server.server"],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(
            read,
            write,
            read_timeout_seconds=120.0,
        ) as session:

            await session.initialize()

            calls = [
                (
                    "resolve_location",
                    {"name": "جباليا"},
                    {"status": "resolved", "match_count": 1},
                ),
                (
                    "resolve_location",
                    {"name": "غزة"},
                    {"status": "ambiguous", "match_count": 2},
                ),
                (
                    "resolve_location",
                    {"name": "London"},
                    {"status": "not_found", "match_count": 0},
                ),
                (
                    "get_locality_population",
                    {
                        "locality_code": "24552790",
                        "year": 2025,
                    },
                    {
                        "population": 221288,
                        "year": 2025,
                    },
                ),
                (
                    "get_area_relationships",
                    {
                        "area_type": "locality",
                        "area_code": "24552790",
                    },
                    {
                        "total_relationships": 12,
                        "dominant_relationships": 11,
                    },
                ),
                (
                    "get_area_geometry",
                    {
                        "area_type": "locality",
                        "area_code": "24552790",
                    },
                    {"type": "Feature"},
                ),
                (
                    "get_features_by_area",
                    {
                        "layer_name": "unosat_buildings_gaza",
                        "area_type": "locality",
                        "area_code": "24552790",
                        "limit": 3,
                    },
                    {
                        "matched_features": 15495,
                        "returned_features": 3,
                        "truncated": True,
                    },
                ),
            ]

            for tool_name, arguments, expected in calls:
                result = await session.call_tool(
                    tool_name,
                    arguments=arguments,
                )

                assert result.is_error is not True, (
                    f"{tool_name} failed: {result.content}"
                )

                payload = result.structured_content

                if payload is None:
                    text_blocks = [
                        block.text
                        for block in result.content
                        if block.type == "text"
                    ]

                    assert text_blocks

                    payload = json.loads(
                        "\n".join(text_blocks)
                    )

                assert isinstance(payload, dict)

                json.dumps(payload, allow_nan=False)

                for key, value in expected.items():
                    assert payload[key] == value, (
                        f"{tool_name}: unexpected {key}"
                    )

                print(f"{tool_name}: PASS")


def test_geographic_tool_execution():
    required_files = [
        "data/processed/rubble_loop.gpkg",
        "data/outputs/supplementary/gaza_localities.gpkg",
        "data/outputs/supplementary/gaza_neighborhoods.gpkg",
        "data/outputs/supplementary/pcbs_population_by_locality.csv",
        "data/outputs/supplementary/neighborhood_locality_intersections.csv",
    ]

    missing = [
        path for path in required_files
        if not (PROJECT_ROOT / path).is_file()
    ]

    if missing:
        pytest.skip(
            "Processed data unavailable: "
            + ", ".join(missing)
        )

    asyncio.run(
        asyncio.wait_for(
            _check_geographic_tool_execution(),
            timeout=300,
        )
    )
