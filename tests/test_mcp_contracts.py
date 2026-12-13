
"""Tests for MCP tool schemas and input validation."""

import asyncio
import sys

import pytest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


SERVER_PARAMS = StdioServerParameters(
    command=sys.executable,
    args=["-m", "rubbleloop.mcp_server.server"],
)


async def check_tool_contracts():
    async with stdio_client(SERVER_PARAMS) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            response = await session.list_tools()
            tools = {
                tool.name: tool for tool in response.tools
            }

            assert len(tools) == 18

            for name, tool in tools.items():
                assert tool.description, name
                assert tool.input_schema is not None, name
                assert tool.output_schema is not None, name

            constraints = [
                ("get_debris_by_area", "limit", 1, 193),
                ("get_debris_clusters", "limit", 1, 100),
                ("find_nearby_features", "limit", 1, 100),
                ("get_residential_exposure", "limit", 1, 100),
                ("get_residential_debris_exposure", "limit", 1, 100),
                ("get_population_exposure", "limit", 1, 100),
                ("get_priority_ranking", "limit", 1, 100),
                ("get_features_by_area", "limit", 1, 100),
                ("get_locality_population", "year", 2017, 2026),
                ("get_cluster_facility_proximity", "limit", 1, 100),
("get_cluster_facility_proximity", "facility_limit", 1, 100),
            ]

            for name, field, minimum, maximum in constraints:
                schema = tools[name].input_schema
                prop = schema["properties"][field]

                assert prop["minimum"] == minimum
                assert prop["maximum"] == maximum

            positive_fields = [
                ("get_debris_clusters", "eps"),
                ("find_nearby_features", "distance_m"),
                ("get_road_damage", "distance_m"),
                ("get_population_near_debris", "distance_m"),
                ("get_cluster_facility_proximity", "distance_m"),
("get_cluster_facility_proximity", "eps"),
            ]

            for name, field in positive_fields:
                prop = tools[name].input_schema["properties"][field]
                assert prop["exclusiveMinimum"] == 0

            prop = tools["get_debris_clusters"].input_schema[
                "properties"
            ]["min_samples"]
            cluster_properties = tools[
    "get_cluster_facility_proximity"
            ].input_schema["properties"]

            assert cluster_properties["min_samples"]["minimum"] == 1

            assert any(
    item.get("minimum") == 0
    for item in cluster_properties["cluster_id"]["anyOf"]
)

            assert prop["minimum"] == 1


def test_tool_contracts():
    asyncio.run(check_tool_contracts())


INVALID_REQUESTS = [
    ("get_debris_by_area", {"area_type": "city"}),
    ("get_debris_by_area", {"area_type": "locality", "limit": 0}),
    ("get_debris_by_area", {"area_type": "locality", "limit": 194}),
    ("get_debris_by_area", {"area_type": "locality", "limit": True}),
    ("get_debris_by_area", {"area_type": "locality", "limit": "5"}),
    ("get_debris_by_area", {"area_type": "locality", "area_code": ""}),
    ("get_debris_clusters", {"eps": -100}),
    ("get_debris_clusters", {"min_samples": 0}),
    ("get_debris_clusters", {"limit": 101}),
    ("find_nearby_features", {"target_layer": "invalid"}),
    ("find_nearby_features", {
        "target_layer": "critical_facility_points_gaza",
        "distance_m": 0,
    }),
    ("get_road_damage", {"distance_m": -10}),
    ("get_road_damage", {"distance_m": True}),
    ("get_residential_exposure", {"osm_id": ""}),
    ("get_residential_debris_exposure", {"rank_by": "invalid"}),
    ("get_residential_debris_exposure", {"limit": -1}),
    ("get_population_exposure", {"osm_id": "   "}),
    ("get_priority_ranking", {"limit": 2.5}),
    ("resolve_location", {"name": ""}),
    ("resolve_location", {"name": "   "}),
    ("resolve_location", {}),
    ("resolve_location", {"name": "Gaza", "area_type": "city"}),
    ("get_locality_population", {
        "locality_code": "24552790",
        "year": 2027,
    }),
    ("get_locality_population", {
        "locality_code": "24552790",
        "year": "2025",
    }),
    ("get_area_relationships", {
        "area_type": "governorate",
        "area_code": "2455",
    }),
    ("get_area_geometry", {
        "area_type": "locality",
        "area_code": "",
    }),
    ("get_features_by_area", {
        "layer_name": "invalid",
        "area_type": "locality",
        "area_code": "24552790",
    }),
    ("get_features_by_area", {
        "layer_name": "unosat_buildings_gaza",
        "area_type": "locality",
        "area_code": "24552790",
        "limit": 101,
    }),
    ("get_building_damage", {
        "group_by": "damage_class",
        "area_name": "Gaza",
    }),
    ("get_population_near_debris", {"distance_m": 0}),
("get_population_near_debris", {"distance_m": -100}),
("get_population_near_debris", {"distance_m": True}),
("get_population_near_debris", {"distance_m": "100"}),

("get_cluster_facility_proximity", {"distance_m": 0}),
("get_cluster_facility_proximity", {"distance_m": -100}),
("get_cluster_facility_proximity", {"distance_m": True}),
("get_cluster_facility_proximity", {"distance_m": "1000"}),
("get_cluster_facility_proximity", {"eps": 0}),
("get_cluster_facility_proximity", {"eps": -250}),
("get_cluster_facility_proximity", {"min_samples": 0}),
("get_cluster_facility_proximity", {"min_samples": 2.5}),
("get_cluster_facility_proximity", {"cluster_id": -1}),
("get_cluster_facility_proximity", {"cluster_id": True}),
("get_cluster_facility_proximity", {"limit": 0}),
("get_cluster_facility_proximity", {"limit": 101}),
("get_cluster_facility_proximity", {"facility_limit": 0}),
("get_cluster_facility_proximity", {"facility_limit": 101}),

]


async def check_invalid_requests():
    async with stdio_client(SERVER_PARAMS) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            for name, arguments in INVALID_REQUESTS:
                result = await session.call_tool(
                    name,
                    arguments=arguments,
                )

                assert result.is_error is True, (
                    f"{name} accepted invalid arguments: "
                    f"{arguments}"
                )

                print(f"{name}: rejected {arguments}")


def test_invalid_tool_requests():
    asyncio.run(check_invalid_requests())
