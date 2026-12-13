
"""Tests for the RubbleLoop LLM MCP client."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from rubbleloop.llm.mcp_client import (
    MCPToolError,
    RubbleLoopMCPClient,
)


@pytest.fixture
def client():
    return RubbleLoopMCPClient()


@pytest.fixture
def session():
    return AsyncMock()


def make_result(
    structured_content=None,
    content=None,
    is_error=False,
):
    return SimpleNamespace(
        structured_content=structured_content,
        content=content or [],
        is_error=is_error,
    )


def test_client_initialization(client):
    assert client.timeout == 120.0
    assert client.server_params.args == [
        "-m",
        "rubbleloop.mcp_server.server",
    ]


def test_custom_timeout():
    client = RubbleLoopMCPClient(timeout=30.0)

    assert client.timeout == 30.0


def test_list_tools(client, session):
    tool = MagicMock()

    tool.model_dump.return_value = {
        "name": "health_check",
        "description": "Check server health.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    }

    session.list_tools.return_value = SimpleNamespace(
        tools=[tool]
    )

    result = asyncio.run(client.list_tools(session))

    assert len(result) == 1
    assert result[0]["name"] == "health_check"
    assert "inputSchema" in result[0]

    session.list_tools.assert_awaited_once()

    tool.model_dump.assert_called_once_with(
        mode="json",
        by_alias=True,
        exclude_none=True,
    )


def test_empty_tool_list(client, session):
    session.list_tools.return_value = SimpleNamespace(
        tools=[]
    )

    result = asyncio.run(client.list_tools(session))

    assert result == []


def test_structured_tool_response(client, session):
    payload = {"status": "ok"}

    session.call_tool.return_value = make_result(
        structured_content=payload,
    )

    result = asyncio.run(
        client.call_tool(session, "health_check")
    )

    assert result == payload

    session.call_tool.assert_awaited_once_with(
        "health_check",
        arguments={},
    )


def test_tool_arguments_forwarded(client, session):
    arguments = {
        "area_type": "locality",
        "area_code": "24552790",
    }

    session.call_tool.return_value = make_result(
        structured_content={"results": []},
    )

    asyncio.run(
        client.call_tool(
            session,
            "get_debris_by_area",
            arguments,
        )
    )

    session.call_tool.assert_awaited_once_with(
        "get_debris_by_area",
        arguments=arguments,
    )


def test_json_text_response(client, session):
    payload = {
        "status": "resolved",
        "name_ar": "جباليا",
    }

    session.call_tool.return_value = make_result(
        content=[
            SimpleNamespace(
                type="text",
                text=json.dumps(payload),
            )
        ]
    )

    result = asyncio.run(
        client.call_tool(
            session,
            "resolve_location",
            {"name": "جباليا"},
        )
    )

    assert result == payload


def test_tool_execution_error(client, session):
    session.call_tool.return_value = make_result(
        is_error=True,
    )

    with pytest.raises(MCPToolError, match="failed"):
        asyncio.run(
            client.call_tool(session, "unknown_tool")
        )


def test_missing_response_content(client, session):
    session.call_tool.return_value = make_result()

    with pytest.raises(MCPToolError, match="no content"):
        asyncio.run(
            client.call_tool(session, "health_check")
        )


def test_invalid_json_response(client, session):
    session.call_tool.return_value = make_result(
        content=[
            SimpleNamespace(
                type="text",
                text="Invalid JSON",
            )
        ]
    )

    with pytest.raises(MCPToolError, match="invalid JSON"):
        asyncio.run(
            client.call_tool(session, "health_check")
        )


@pytest.mark.parametrize(
    "payload",
    [[], "text", 123, True],
)
def test_invalid_payload_type(client, session, payload):
    session.call_tool.return_value = make_result(
        structured_content=payload,
    )

    with pytest.raises(MCPToolError, match="invalid payload"):
        asyncio.run(
            client.call_tool(session, "health_check")
        )


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        object(),
    ],
)
def test_non_json_safe_payload(client, session, value):
    session.call_tool.return_value = make_result(
        structured_content={"value": value},
    )

    with pytest.raises(MCPToolError, match="non-JSON-safe"):
        asyncio.run(
            client.call_tool(session, "health_check")
        )


@pytest.mark.parametrize(
    "tool_name",
    ["", " ", None, 123],
)
def test_invalid_tool_name(client, session, tool_name):
    with pytest.raises(ValueError, match="Tool name"):
        asyncio.run(
            client.call_tool(session, tool_name)
        )

    session.call_tool.assert_not_called()


@pytest.mark.parametrize(
    "arguments",
    [[], "invalid", 123, True],
)
def test_invalid_arguments(client, session, arguments):
    with pytest.raises(ValueError, match="dictionary"):
        asyncio.run(
            client.call_tool(
                session,
                "health_check",
                arguments,
            )
        )

    session.call_tool.assert_not_called()


def test_transport_error_propagation(client, session):
    session.call_tool.side_effect = RuntimeError(
        "Simulated connection failure"
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated connection failure",
    ):
        asyncio.run(
            client.call_tool(session, "health_check")
        )


async def check_real_mcp_connection():
    client = RubbleLoopMCPClient()

    async with client.connect() as session:
        tools = await client.list_tools(session)

        names = {tool["name"] for tool in tools}

        assert len(tools) == 19
        assert "health_check" in names
        assert "resolve_location" in names
        assert "get_debris_by_area" in names
        assert "get_priority_ranking" in names

        for tool in tools:
            assert tool["name"]
            assert tool["description"]
            assert "inputSchema" in tool
            assert "outputSchema" in tool

        result = await client.call_tool(
            session,
            "health_check",
        )

        assert result == {
            "status": "ok",
            "service": "RubbleLoop MCP Server",
        }


def test_real_mcp_connection():
    asyncio.run(
        asyncio.wait_for(
            check_real_mcp_connection(),
            timeout=60,
        )
    )
