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
        "compose_draft",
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


def test_tool_api_search_without_query(client):
    res = client.post(
        "/api/tools/search_posts", json={"arguments": {"days": 1}}
    )

    data = res.get_json()["result"]
    assert res.status_code == 200
    assert data["mode"] == "browse"
    assert data["count"] == 0


def test_tool_api_tool_failed_is_500(client, monkeypatch):
    from tools import registry

    def boom(args):
        raise RuntimeError("boom")

    monkeypatch.setitem(registry.TOOLS["get_post"], "handler", boom)

    res = client.post(
        "/api/tools/get_post", json={"arguments": {"post_id": "p1"}}
    )

    assert res.status_code == 500
    assert res.get_json()["error"]["code"] == "TOOL_FAILED"


def test_tool_api_llm_bad_output_is_502(client, monkeypatch):
    from tools import registry
    from tools.errors import ToolError

    def bad(args):
        raise ToolError("LLM_BAD_OUTPUT", "bad output")

    monkeypatch.setitem(registry.TOOLS["suggest_tags"], "handler", bad)

    res = client.post(
        "/api/tools/suggest_tags", json={"arguments": {"title": "t"}}
    )

    assert res.status_code == 502
    assert res.get_json()["error"]["code"] == "LLM_BAD_OUTPUT"


def test_tool_api_logs_filter_by_trace_id(client):
    from tools import registry

    registry.clear_call_log()
    registry.run("get_post", {"post_id": "missing"}, trace_id="run-1", step=1)
    registry.run("get_post", {"post_id": "missing"}, trace_id="run-2", step=1)

    data = client.get("/api/tools/logs?trace_id=run-1").get_json()

    assert [call["trace_id"] for call in data["calls"]] == ["run-1"]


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


def test_tool_api_compose_draft_does_not_save(client, monkeypatch):
    import llm
    from tools import handlers

    monkeypatch.setattr(
        handlers,
        "search_posts",
        lambda args: {"mode": "search", "count": 0, "results": []},
    )
    monkeypatch.setattr(
        handlers,
        "suggest_tags",
        lambda args: {"tags": ["rag"], "source": "llm"},
    )
    monkeypatch.setattr(
        llm,
        "chat",
        lambda messages, **kwargs: '{"title": "초안", "body": "본문"}',
    )
    before = client.get("/api/posts").get_json()["total"]

    res = client.post(
        "/api/tools/compose_draft",
        json={"arguments": {"topic": "RAG"}},
    )

    assert res.status_code == 200
    assert res.get_json()["result"] == {
        "title": "초안",
        "body": "본문",
        "tags": ["rag"],
    }
    assert client.get("/api/posts").get_json()["total"] == before


def test_tool_api_llm_failed_is_502(client, monkeypatch):
    import llm

    def boom(messages, **kwargs):
        raise llm.LLMError("provider down")

    monkeypatch.setattr(llm, "chat", boom)

    res = client.post(
        "/api/tools/suggest_title",
        json={"arguments": {"body": "본문"}},
    )

    assert res.status_code == 502
    data = res.get_json()
    assert data["ok"] is False
    assert data["error"]["code"] == "LLM_FAILED"
    assert data["error"]["message"] == "LLM 호출에 실패했습니다."
