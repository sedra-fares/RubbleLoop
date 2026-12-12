
"""Tests for the RubbleLoop MCP server foundation."""

import asyncio
import sys
from unittest import result

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.mcpserver import MCPServer

from rubbleloop.mcp_server.server import health_check, mcp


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

            # Initialize the MCP connection.
            initialization = await session.initialize()
            assert initialization is not None

            # Discover registered tools.
            tools = await session.list_tools()
            tool_names = [tool.name for tool in tools.tools]

            assert "health_check" in tool_names

            # Execute the tool through the MCP protocol.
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
        asyncio.wait_for(_check_mcp_protocol(), timeout=30)
    )
