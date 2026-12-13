"""MCP adapter: JSON-RPC tools/list·tools/call → MCP CallToolResult."""

import json

import repo
from tools import mcp


def test_initialize_returns_protocol_and_server_info():
    response = mcp.handle(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    )

    result = response["result"]
    assert result["protocolVersion"] == mcp.PROTOCOL_VERSION
    assert "tools" in result["capabilities"]
    assert result["serverInfo"]["name"] == "ai-board-helper"


def test_tools_list_exposes_registry_schemas():
    response = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})

    tools = {tool["name"]: tool for tool in response["result"]["tools"]}
    assert "search_posts" in tools
    assert tools["search_posts"]["inputSchema"]["required"] == ["query"]


def test_tools_call_success_wraps_content_and_structured_content(db):
    post = repo.create_post(title="t", body="b", author="a", tags=[])

    response = mcp.handle(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_post", "arguments": {"post_id": post["id"]}},
        }
    )

    result = response["result"]
    assert result["isError"] is False
    assert result["structuredContent"]["ok"] is True
    assert result["structuredContent"]["result"]["post"]["title"] == "t"
    text = json.loads(result["content"][0]["text"])
    assert text["tool"] == "get_post"


def test_tools_call_error_keeps_structured_error(db):
    response = mcp.handle(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "get_post", "arguments": {"post_id": "missing"}},
        }
    )

    result = response["result"]
    assert result["isError"] is True
    assert result["structuredContent"]["error"]["code"] == "POST_NOT_FOUND"
    assert "글을 찾을 수 없습니다" in result["content"][0]["text"]


def test_tools_call_invalid_arguments_is_tool_error():
    response = mcp.handle(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "search_posts", "arguments": {}},
        }
    )

    result = response["result"]
    assert result["isError"] is True
    assert result["structuredContent"]["error"]["code"] == "INVALID_ARGUMENTS"


def test_unknown_method_is_jsonrpc_error():
    response = mcp.handle({"jsonrpc": "2.0", "id": 6, "method": "nope"})

    assert response["error"]["code"] == -32601


def test_tools_call_without_name_is_invalid_params():
    response = mcp.handle(
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {}}
    )

    assert response["error"]["code"] == -32602


def test_unknown_tool_is_invalid_params():
    response = mcp.handle(
        {
            "jsonrpc": "2.0",
            "id": 8,
            "method": "tools/call",
            "params": {"name": "nope", "arguments": {}},
        }
    )

    assert response["error"]["code"] == -32602
    assert response["error"]["data"] == {"tool": "nope"}


def test_notification_has_no_response():
    assert mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_invalid_request_is_rejected():
    response = mcp.handle([])

    assert response["error"]["code"] == -32600
