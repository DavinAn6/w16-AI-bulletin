"""Tool HTTP API."""


def test_list_tools_api(client):
    data = client.get("/api/tools").get_json()

    names = {tool["name"] for tool in data["tools"]}
    assert names == {
        "search_posts",
        "get_post",
        "detect_duplicate",
        "suggest_title",
        "suggest_tags",
        "weekly_report",
        "summarize_thread",
    }


def test_tool_api_runs_get_post(client):
    post = client.post(
        "/api/posts", json={"title": "t", "body": "b", "author": "a"}
    ).get_json()

    res = client.post(
        "/api/tools/get_post", json={"arguments": {"post_id": post["id"]}}
    )

    assert res.status_code == 200
    assert res.get_json()["result"]["post"]["title"] == "t"


def test_tool_api_invalid_arguments(client):
    res = client.post("/api/tools/search_posts", json={"arguments": {}})

    assert res.status_code == 400
    assert res.get_json()["error"]["code"] == "INVALID_ARGUMENTS"


def test_tool_api_unknown_tool(client):
    res = client.post("/api/tools/nope", json={"arguments": {}})

    assert res.status_code == 404
    assert res.get_json()["error"]["code"] == "UNKNOWN_TOOL"


def test_tool_api_requires_arguments_object(client):
    res = client.post("/api/tools/get_post", json={"arguments": []})

    assert res.status_code == 400
    assert res.get_json()["error"]["code"] == "INVALID_ARGUMENTS"


def test_tool_api_exposes_call_log(client):
    from tools import registry

    registry.clear_call_log()
    post = client.post(
        "/api/posts", json={"title": "로그", "body": "본문", "author": "a"}
    ).get_json()
    client.post(
        "/api/tools/get_post", json={"arguments": {"post_id": post["id"]}}
    )

    data = client.get("/api/tools/logs").get_json()

    assert data["calls"][-1]["tool"] == "get_post"
    assert data["calls"][-1]["ok"] is True
