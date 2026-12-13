
"""MCP client for the RubbleLoop LLM assistant."""

import json
import sys
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class MCPToolError(RuntimeError):
    """Raised when an MCP tool cannot be executed successfully."""


class RubbleLoopMCPClient:
    """Discover and execute tools through the RubbleLoop MCP server."""

    def __init__(self, timeout: float = 120.0) -> None:
        self.timeout = timeout

        self.server_params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "rubbleloop.mcp_server.server"],
        )

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[ClientSession]:
        """Open and initialize an MCP session."""

        async with stdio_client(self.server_params) as (read, write):
            async with ClientSession(
                read,
                write,
                read_timeout_seconds=self.timeout,
            ) as session:
                await session.initialize()
                yield session

    async def list_tools(
        self,
        session: ClientSession,
    ) -> list[dict[str, Any]]:
        """Discover available tools and their schemas."""

        response = await session.list_tools()

        return [
            tool.model_dump(
                mode="json",
                by_alias=True,
                exclude_none=True,
            )
            for tool in response.tools
        ]

    async def call_tool(
        self,
        session: ClientSession,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute an MCP tool and return its JSON payload."""

        if not isinstance(tool_name, str) or not tool_name.strip():
            raise ValueError("Tool name must not be empty.")

        if arguments is None:
            arguments = {}

        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a dictionary.")

        result = await session.call_tool(
            tool_name,
            arguments=arguments,
        )

        if result.is_error:
            raise MCPToolError(
                f"MCP tool '{tool_name}' failed."
            )

        payload = result.structured_content

        if payload is None:
            text_blocks = [
                block.text
                for block in result.content
                if block.type == "text"
            ]

            if not text_blocks:
                raise MCPToolError(
                    f"Tool '{tool_name}' returned no content."
                )

            try:
                payload = json.loads("\n".join(text_blocks))
            except json.JSONDecodeError as exc:
                raise MCPToolError(
                    f"Tool '{tool_name}' returned invalid JSON."
                ) from exc

        if not isinstance(payload, dict):
            raise MCPToolError(
                f"Tool '{tool_name}' returned an invalid payload."
            )

        try:
            json.dumps(payload, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise MCPToolError(
                f"Tool '{tool_name}' returned non-JSON-safe data."
            ) from exc

        return payload
