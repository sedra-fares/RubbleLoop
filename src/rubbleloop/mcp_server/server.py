
"""MCP server for RubbleLoop spatial decision support."""

from mcp.server.mcpserver import MCPServer

from rubbleloop.mcp_server.analysis_tools import (
    get_debris_statistics,
    get_debris_by_area,
    get_building_damage,
    get_debris_clusters,
    find_nearby_features,
    get_locality_priority_comparison,
    get_road_damage,
    get_residential_exposure,
    get_population_exposure,
    get_priority_ranking,
    get_residential_debris_exposure,
    get_population_near_debris,
    get_cluster_facility_proximity,
)

from rubbleloop.mcp_server.geographic_tools import (
    resolve_location,
    get_locality_population,
    get_area_relationships,
    get_area_geometry,
    get_features_by_area,
)


mcp = MCPServer("RubbleLoop")


@mcp.tool()
def health_check() -> dict[str, str]:
    """Check whether the RubbleLoop MCP server is available."""
    return {
        "status": "ok",
        "service": "RubbleLoop MCP Server",
    }


# Spatial analysis tools
mcp.tool()(get_debris_statistics)
mcp.tool()(get_debris_by_area)
mcp.tool()(get_building_damage)
mcp.tool()(get_debris_clusters)
mcp.tool()(get_cluster_facility_proximity)
mcp.tool()(find_nearby_features)
mcp.tool()(get_road_damage)
mcp.tool()(get_residential_exposure)
mcp.tool()(get_residential_debris_exposure)
mcp.tool()(get_population_exposure)
mcp.tool()(get_population_near_debris)
mcp.tool()(get_priority_ranking)
mcp.tool()(get_locality_priority_comparison)


# Geographic tools
mcp.tool()(resolve_location)
mcp.tool()(get_locality_population)
mcp.tool()(get_area_relationships)
mcp.tool()(get_area_geometry)
mcp.tool()(get_features_by_area)


def main() -> None:
    """Start the MCP server using stdio transport."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
