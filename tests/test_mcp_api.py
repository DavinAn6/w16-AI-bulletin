"""MCP JSON-RPC HTTP endpoint."""


def rpc(method, params=None, id=1):
    payload = {"jsonrpc": "2.0", "id": id, "method": method}
    if params is not None:
        payload["params"] = params
    return payload


def test_mcp_initialize_api(client):
    res = client.post("/mcp", json=rpc("initialize", {}))

    assert res.status_code == 200
    assert res.get_json()["result"]["serverInfo"]["name"] == "ai-board-helper"


def test_mcp_tools_list_api(client):
    res = client.post("/mcp", json=rpc("tools/list"))

    names = {tool["name"] for tool in res.get_json()["result"]["tools"]}
    assert "search_posts" in names


def test_mcp_tools_call_api(client):
    post = client.post(
        "/api/posts", json={"title": "mcp", "body": "b", "author": "a"}
    ).get_json()

    res = client.post(
        "/mcp",
        json=rpc(
            "tools/call",
            {"name": "get_post", "arguments": {"post_id": post["id"]}},
        ),
    )

    data = res.get_json()["result"]
    assert res.status_code == 200
    assert data["isError"] is False
    assert data["structuredContent"]["result"]["post"]["title"] == "mcp"


def test_mcp_notification_returns_no_content(client):
    res = client.post(
        "/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}
    )

    assert res.status_code == 204
    assert res.data == b""


def test_mcp_parse_error(client):
    res = client.post("/mcp", data="{", content_type="application/json")

    assert res.status_code == 400
    assert res.get_json()["error"]["code"] == -32700
