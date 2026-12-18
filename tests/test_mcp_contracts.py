
"""Tests for MCP tool schemas and input validation."""

import asyncio
import sys
import pytest

from pydantic import ValidationError

from rubbleloop.mcp_server.schemas import (
    SpatialAreaReference,
    SpatialMetric,
    SpatialFeatureReference,
    SpatialMetadata,
    SpatialToolOutput,
)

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

            assert len(tools) == 19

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
                ("get_locality_priority_comparison", "limit", 1, 33),
                ("get_locality_priority_comparison", "population_year", 2017, 2026),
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

            # DBSCAN minimum samples constraint
            debris_properties = tools[
                "get_debris_clusters"
            ].input_schema["properties"]

            assert debris_properties["min_samples"]["minimum"] == 1

            # Cluster-facility proximity constraints
            cluster_properties = tools[
                "get_cluster_facility_proximity"
            ].input_schema["properties"]

            assert cluster_properties["min_samples"]["minimum"] == 1

            assert any(
                item.get("minimum") == 0
                for item in cluster_properties["cluster_id"]["anyOf"]
            )

            # Locality priority comparison constraints
            locality_properties = tools[
                "get_locality_priority_comparison"
            ].input_schema["properties"]

            assert locality_properties["include_unscored"]["type"] == "boolean"
            assert locality_properties["include_unscored"]["default"] is False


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

    ("get_locality_priority_comparison", {"locality_code": ""}),
    ("get_locality_priority_comparison", {"locality_code": "   "}),
    ("get_locality_priority_comparison", {"locality_code": 123}),
    ("get_locality_priority_comparison", {"population_year": 2016}),
    ("get_locality_priority_comparison", {"population_year": 2027}),
    ("get_locality_priority_comparison", {"population_year": True}),
    ("get_locality_priority_comparison", {"population_year": "2026"}),
    ("get_locality_priority_comparison", {"population_year": 2026.0}),
    ("get_locality_priority_comparison", {"include_unscored": "true"}),
    ("get_locality_priority_comparison", {"include_unscored": 1}),
    ("get_locality_priority_comparison", {"include_unscored": None}),
    ("get_locality_priority_comparison", {"limit": 0}),
    ("get_locality_priority_comparison", {"limit": 34}),
    ("get_locality_priority_comparison", {"limit": -1}),
    ("get_locality_priority_comparison", {"limit": True}),
    ("get_locality_priority_comparison", {"limit": 2.5}),
    ("get_locality_priority_comparison", {"limit": "10"}),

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


# ============================================================
# Shared spatial response contracts — MCP-007
# ============================================================


def test_spatial_area_reference():
    area = SpatialAreaReference(
        area_type="locality",
        area_code="MOCK_001",
        name="Jabalia",
    )

    assert area.area_type == "locality"
    assert area.area_code == "MOCK_001"
    assert area.name == "Jabalia"


def test_spatial_area_reference_invalid_type():
    with pytest.raises(ValidationError):
        SpatialAreaReference(
            area_type="invalid",
            area_code="MOCK_001",
        )


@pytest.mark.parametrize("area_code", ["", "   "])
def test_spatial_area_reference_invalid_code(area_code):
    with pytest.raises(ValidationError):
        SpatialAreaReference(
            area_type="locality",
            area_code=area_code,
        )


def test_spatial_metric():
    metric = SpatialMetric(
        label="Total debris",
        value=5000.0,
        unit="tonnes",
    )

    assert metric.value == 5000.0
    assert metric.unit == "tonnes"


def test_spatial_metric_preserves_missing_value():
    metric = SpatialMetric(
        label="Estimated population",
        value=None,
        unit="people",
    )

    assert metric.model_dump()["value"] is None


def test_spatial_metric_preserves_zero():
    metric = SpatialMetric(
        label="Debris quantity",
        value=0,
        unit="tonnes",
    )

    assert metric.model_dump()["value"] == 0


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), float("-inf")],
)
def test_spatial_metric_rejects_non_finite_values(value):
    with pytest.raises(ValidationError):
        SpatialMetric(
            label="Total debris",
            value=value,
            unit="tonnes",
        )


def test_spatial_feature_reference():
    reference = SpatialFeatureReference(
        layer_name="residential_areas_gaza",
        id_field="osm_id",
        feature_ids=["MOCK_001", "MOCK_002"],
    )

    assert reference.layer_name == "residential_areas_gaza"
    assert reference.id_field == "osm_id"
    assert len(reference.feature_ids) == 2


def test_spatial_feature_reference_rejects_empty_ids():
    with pytest.raises(ValidationError):
        SpatialFeatureReference(
            layer_name="residential_areas_gaza",
            id_field="osm_id",
            feature_ids=[],
        )


def test_spatial_metadata_defaults():
    metadata = SpatialMetadata(
        analysis_type="debris_statistics",
    )

    assert metadata.areas == []
    assert metadata.metrics == []
    assert metadata.feature_refs == []
    assert metadata.limitations == []


def test_spatial_metadata_rejects_extra_fields():
    with pytest.raises(ValidationError):
        SpatialMetadata(
            analysis_type="debris_statistics",
            unsupported_field=True,
        )


@pytest.mark.parametrize("analysis_type", ["", "   "])
def test_spatial_metadata_invalid_analysis_type(analysis_type):
    with pytest.raises(ValidationError):
        SpatialMetadata(
            analysis_type=analysis_type,
        )


def test_spatial_output_without_metadata():
    output = SpatialToolOutput()

    assert output.spatial_metadata is None
    assert "spatial_metadata" not in output.model_dump()
    assert "spatial_metadata" not in output.model_dump(mode="json")


def test_spatial_output_with_metadata():
    output = SpatialToolOutput(
        spatial_metadata=SpatialMetadata(
            analysis_type="debris_by_area",
            areas=[
                SpatialAreaReference(
                    area_type="locality",
                    area_code="MOCK_001",
                    name="Jabalia",
                )
            ],
            metrics=[
                SpatialMetric(
                    label="Total debris",
                    value=5000.0,
                    unit="tonnes",
                )
            ],
            feature_refs=[
                SpatialFeatureReference(
                    layer_name="unep_debris_gaza",
                    id_field="source_fid",
                    feature_ids=["MOCK_001"],
                )
            ],
            limitations=[
                "Synthetic test data."
            ],
        )
    )

    payload = output.model_dump(mode="json")
    metadata = payload["spatial_metadata"]

    assert metadata["analysis_type"] == "debris_by_area"
    assert metadata["areas"][0]["area_code"] == "MOCK_001"
    assert metadata["metrics"][0]["value"] == 5000.0
    assert metadata["metrics"][0]["unit"] == "tonnes"
    assert metadata["feature_refs"][0]["feature_ids"] == [
        "MOCK_001"
    ]
    assert metadata["limitations"] == [
        "Synthetic test data."
    ]


def test_spatial_output_json_round_trip():
    original = SpatialToolOutput(
        spatial_metadata=SpatialMetadata(
            analysis_type="priority_ranking",
        )
    )

    restored = SpatialToolOutput.model_validate_json(
        original.model_dump_json()
    )

    assert restored == original
