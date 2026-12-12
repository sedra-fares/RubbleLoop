
"""MCP server foundation for RubbleLoop."""

from mcp.server.mcpserver import MCPServer


mcp = MCPServer("RubbleLoop")


@mcp.tool()
def health_check() -> dict[str, str]:
    """Check whether the RubbleLoop MCP server is available."""
    return {
        "status": "ok",
        "service": "RubbleLoop MCP Server",
    }


def main() -> None:
    """Start the MCP server using stdio transport."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
