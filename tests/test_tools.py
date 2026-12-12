"""MCP tool registry와 handler."""

import pytest

import config
import repo
from tools import handlers, registry


@pytest.fixture(autouse=True)
def clear_tool_log():
    registry.clear_call_log()


def test_list_tools_exposes_schema():
    tools = {tool["name"]: tool for tool in registry.list_tools()}

    assert set(tools) == {
        "search_posts",
        "get_post",
        "detect_duplicate",
        "suggest_tags",
    }
    assert tools["search_posts"]["inputSchema"]["required"] == ["query"]
    assert "handler" not in tools["search_posts"]


def test_unknown_tool_returns_structured_error():
    result = registry.run("nope", {})

    assert result["ok"] is False
    assert result["error"]["code"] == "UNKNOWN_TOOL"


def test_missing_required_argument():
    result = registry.run("search_posts", {})

    assert result["ok"] is False
    assert result["error"]["code"] == "INVALID_ARGUMENTS"
    assert result["error"]["details"] == {"field": "query", "reason": "required"}


def test_unknown_argument_is_rejected():
    result = registry.run("search_posts", {"query": "x", "extra": 1})

    assert result["error"]["code"] == "INVALID_ARGUMENTS"
    assert result["error"]["details"] == {"field": "extra", "reason": "unknown"}


def test_limit_must_be_integer_in_range():
    for limit in ["5", 0, 11, True]:
        result = registry.run("search_posts", {"query": "x", "limit": limit})
        assert result["error"]["code"] == "INVALID_ARGUMENTS", limit


def test_defaults_are_applied(monkeypatch):
    captured = {}

    def fake_handler(args):
        captured.update(args)
        return {"count": 0, "results": []}

    monkeypatch.setitem(registry.TOOLS["search_posts"], "handler", fake_handler)

    result = registry.run("search_posts", {"query": "문맥 교환"})

    assert result["ok"] is True
    assert captured == {"query": "문맥 교환", "limit": 5}


def test_handler_exception_becomes_tool_failed(monkeypatch):
    def boom(args):
        raise RuntimeError("boom")

    monkeypatch.setitem(registry.TOOLS["get_post"], "handler", boom)

    result = registry.run("get_post", {"post_id": "p1"})

    assert result["ok"] is False
    assert result["error"]["code"] == "TOOL_FAILED"


def test_call_log_records_success_and_failure(monkeypatch):
    monkeypatch.setitem(
        registry.TOOLS["get_post"],
        "handler",
        lambda args: {"post": {"id": args["post_id"]}},
    )

    registry.run("get_post", {"post_id": "p1"})
    registry.run("get_post", {})

    log = registry.call_log()
    assert len(log) == 2
    assert log[0]["ok"] is True
    assert log[1]["ok"] is False
    assert log[1]["error"] == "INVALID_ARGUMENTS"


def test_search_posts_returns_candidates(monkeypatch):
    monkeypatch.setattr(
        handlers.retriever,
        "search",
        lambda query, k: [
            {
                "post_id": "p1",
                "title": "문맥 교환",
                "score": 0.8,
                "source_type": "post",
                "text": "본문 " * 40,
            }
        ],
    )

    result = registry.run("search_posts", {"query": "문맥 교환", "limit": 3})

    assert result["ok"] is True
    item = result["result"]["results"][0]
    assert item["post_id"] == "p1"
    assert len(item["snippet"]) <= 160


def test_get_post_missing_returns_error(db):
    result = registry.run("get_post", {"post_id": "missing"})

    assert result["ok"] is False
    assert result["error"]["code"] == "POST_NOT_FOUND"


def test_get_post_returns_post(db):
    post = repo.create_post(title="t", body="b", author="a", tags=["os"])

    result = registry.run("get_post", {"post_id": post["id"]})

    assert result["ok"] is True
    assert result["result"]["post"]["title"] == "t"


def test_detect_duplicate_uses_threshold(monkeypatch):
    monkeypatch.setattr(config, "DUPLICATE_THRESHOLD", 0.8)
    monkeypatch.setattr(
        handlers.retriever,
        "search",
        lambda query, k: [
            {
                "post_id": "p1",
                "title": "비슷한 글",
                "score": 0.85,
                "source_type": "post",
                "text": "본문",
            }
        ],
    )

    result = registry.run("detect_duplicate", {"title": "새 글", "body": "내용"})

    assert result["result"]["is_duplicate"] is True
    assert result["result"]["max_score"] == 0.85


def test_suggest_tags_parses_and_normalizes(monkeypatch):
    monkeypatch.setattr(
        handlers.llm,
        "chat",
        lambda messages, **kw: '{"tags": ["RAG", "#embedding", "rag", 3]}',
    )

    result = registry.run("suggest_tags", {"title": "RAG 정리", "body": "임베딩"})

    assert result["result"]["tags"] == ["rag", "embedding"]


def test_suggest_tags_bad_output_is_error(monkeypatch):
    monkeypatch.setattr(
        handlers.llm, "chat", lambda messages, **kw: "태그는 rag입니다"
    )

    result = registry.run("suggest_tags", {"title": "t", "body": "b"})

    assert result["ok"] is False
    assert result["error"]["code"] == "LLM_BAD_OUTPUT"
