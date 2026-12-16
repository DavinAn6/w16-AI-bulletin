"""MCP tool registry와 handler."""

import json
from datetime import datetime, timedelta, timezone

import pytest

import config
import llm
import repo
from tools import handlers, registry


@pytest.fixture(autouse=True)
def clear_tool_log():
    registry.clear_call_log()


def add_post(title, tags, vec):
    post = repo.create_post(title=title, body="본문", author="a", tags=tags)
    repo.replace_chunks(
        post["id"],
        [
            {
                "text": f"{title} 본문",
                "embedding": vec,
                "model": "test",
                "source_type": "post",
            }
        ],
    )
    return post


def add_seed_post(title, tags, vec, created_at):
    post_id = repo.insert_seed_post(
        {
            "title": title,
            "body": "본문",
            "author": "a",
            "tags": tags,
            "_created_at": created_at,
        }
    )
    repo.replace_chunks(
        post_id,
        [
            {
                "text": f"{title} 본문",
                "embedding": vec,
                "model": "test",
                "source_type": "post",
            }
        ],
    )
    return post_id


def test_list_tools_exposes_schema():
    tools = {tool["name"]: tool for tool in registry.list_tools()}

    assert set(tools) == {
        "search_posts",
        "get_post",
        "detect_duplicate",
        "suggest_title",
        "suggest_tags",
        "weekly_report",
        "summarize_thread",
        "compose_draft",
    }
    assert "required" not in tools["search_posts"]["inputSchema"]
    assert "tag" in tools["search_posts"]["inputSchema"]["properties"]
    assert "days" in tools["search_posts"]["inputSchema"]["properties"]
    assert "keyword" in tools["search_posts"]["inputSchema"]["properties"]
    assert "handler" not in tools["search_posts"]


def test_registry_exposes_definitions():
    from tools import definitions

    assert registry.TOOLS is definitions.TOOLS


def test_tool_descriptions_distinguish_search_and_duplicate():
    tools = {tool["name"]: tool for tool in registry.list_tools()}

    assert "중복 판정에는 쓰지 않는다" in tools["search_posts"]["description"]
    assert "일반 검색에는 쓰지 않는다" in tools["detect_duplicate"]["description"]


def test_unknown_tool_returns_structured_error():
    result = registry.run("nope", {})

    assert result["ok"] is False
    assert result["error"]["code"] == "UNKNOWN_TOOL"


def test_search_posts_requires_query_or_filter():
    result = registry.run("search_posts", {})

    assert result["ok"] is False
    assert result["error"]["code"] == "INVALID_ARGUMENTS"
    assert result["error"]["details"] == {"reason": "empty"}


def test_unknown_argument_is_rejected_with_allowed_keys():
    result = registry.run("search_posts", {"query": "x", "extra": 1})

    assert result["error"]["code"] == "INVALID_ARGUMENTS"
    assert result["error"]["details"] == {
        "field": "extra",
        "reason": "unknown",
        "allowed": [
            "days",
            "include_ai_tags",
            "keyword",
            "limit",
            "query",
            "tag",
        ],
    }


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
    assert captured == {"query": "문맥 교환", "limit": 5, "include_ai_tags": False}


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
        lambda query, k, tag=None, days=None, include_ai_tags=False, keyword=None: [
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


def test_search_posts_filters_by_tag(db, monkeypatch):
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    add_post("os 글", ["os"], [1.0, 0.0])
    add_post("network 글", ["network"], [1.0, 0.0])

    result = registry.run("search_posts", {"query": "q", "tag": "os", "limit": 5})

    assert result["ok"] is True
    assert [r["title"] for r in result["result"]["results"]] == ["os 글"]


def test_search_posts_keyword_filters_title_or_body(db, monkeypatch):
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    add_post("문맥 교환 정리", ["os"], [1.0, 0.0])
    add_post("네트워크 정리", ["network"], [1.0, 0.0])

    result = registry.run(
        "search_posts", {"query": "q", "keyword": "문맥", "limit": 5}
    )

    assert [r["title"] for r in result["result"]["results"]] == ["문맥 교환 정리"]


def test_search_posts_normalizes_tag(db, monkeypatch):
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    add_post("os 글", ["OS"], [1.0, 0.0])

    result = registry.run("search_posts", {"query": "q", "tag": "#OS", "limit": 5})

    assert [r["title"] for r in result["result"]["results"]] == ["os 글"]


def test_search_posts_tag_without_match_is_empty(db, monkeypatch):
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    add_post("os 글", ["os"], [1.0, 0.0])

    result = registry.run("search_posts", {"query": "q", "tag": "none"})

    assert result["ok"] is True
    assert result["result"] == {"mode": "search", "count": 0, "results": []}


def test_search_posts_rejects_empty_normalized_tag():
    result = registry.run("search_posts", {"query": "q", "tag": "#"})

    assert result["ok"] is False
    assert result["error"]["code"] == "INVALID_ARGUMENTS"
    assert result["error"]["details"] == {"field": "tag", "reason": "empty"}


def test_search_posts_days_filters_old_posts(db, monkeypatch):
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    now = datetime.now(timezone.utc)
    recent = (now - timedelta(days=1)).isoformat(timespec="seconds")
    old = (now - timedelta(days=30)).isoformat(timespec="seconds")
    add_seed_post("최근 글", ["rag"], [1.0, 0.0], recent)
    add_seed_post("오래된 글", ["rag"], [1.0, 0.0], old)

    result = registry.run("search_posts", {"query": "q", "days": 7, "limit": 5})

    assert [r["title"] for r in result["result"]["results"]] == ["최근 글"]


def test_weekly_report_counts_recent_activity(db):
    now = datetime.now(timezone.utc)
    recent = (now - timedelta(days=1)).isoformat(timespec="seconds")
    old = (now - timedelta(days=30)).isoformat(timespec="seconds")
    repo.insert_seed_post(
        {
            "title": "최근 글",
            "body": "본문",
            "author": "a",
            "tags": ["RAG", "OS"],
            "_created_at": recent,
            "comments": [{"author": "b", "body": "댓글", "created_at": recent}],
        }
    )
    repo.insert_seed_post(
        {
            "title": "오래된 글",
            "body": "본문",
            "author": "a",
            "tags": ["RAG"],
            "_created_at": old,
            "comments": [{"author": "b", "body": "댓글", "created_at": old}],
        }
    )

    result = registry.run("weekly_report", {"days": 7})

    assert result["ok"] is True
    assert result["result"]["post_count"] == 1
    assert result["result"]["comment_count"] == 1
    assert result["result"]["top_tags"] == [
        {"tag": "rag", "count": 1},
        {"tag": "os", "count": 1},
    ]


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

    assert result["result"]["level"] == "duplicate"
    assert result["result"]["is_duplicate"] is True
    assert result["result"]["max_score"] == 0.85
    assert result["result"]["threshold"] == 0.8
    assert result["result"]["similar_threshold"] == 0.7


def test_detect_duplicate_similar_level(monkeypatch):
    monkeypatch.setattr(config, "DUPLICATE_THRESHOLD", 0.8)
    monkeypatch.setattr(config, "SIMILAR_THRESHOLD", 0.7)
    monkeypatch.setattr(
        handlers.retriever,
        "search",
        lambda query, k: [
            {
                "post_id": "p1",
                "title": "같은 주제 글",
                "score": 0.75,
                "source_type": "post",
                "text": "본문",
            }
        ],
    )

    result = registry.run("detect_duplicate", {"title": "새 글", "body": "내용"})

    assert result["result"]["level"] == "similar"
    assert result["result"]["is_duplicate"] is False
    assert result["result"]["candidates"][0]["title"] == "같은 주제 글"


def test_detect_duplicate_none_level_keeps_candidates(monkeypatch):
    monkeypatch.setattr(config, "DUPLICATE_THRESHOLD", 0.8)
    monkeypatch.setattr(config, "SIMILAR_THRESHOLD", 0.7)
    monkeypatch.setattr(
        handlers.retriever,
        "search",
        lambda query, k: [
            {
                "post_id": "p1",
                "title": "무관한 글",
                "score": 0.65,
                "source_type": "post",
                "text": "본문",
            }
        ],
    )

    result = registry.run("detect_duplicate", {"title": "새 글", "body": "내용"})

    assert result["result"]["level"] == "none"
    assert result["result"]["is_duplicate"] is False
    assert result["result"]["candidates"][0]["title"] == "무관한 글"


def test_suggest_tags_parses_and_normalizes(monkeypatch):
    monkeypatch.setattr(
        handlers.llm,
        "chat",
        lambda messages, **kw: '{"tags": ["RAG", "#embedding", "rag", 3]}',
    )

    result = registry.run("suggest_tags", {"title": "RAG 정리", "body": "임베딩"})

    assert result["result"]["tags"] == ["rag", "embedding"]
    assert result["result"]["source"] == "llm"


def test_suggest_tags_bad_output_falls_back(db, monkeypatch):
    repo.create_post(
        title="RAG 정리",
        body="RAG와 임베딩",
        author="a",
        tags=["rag", "embedding"],
    )
    monkeypatch.setattr(
        handlers.llm, "chat", lambda messages, **kw: "태그는 rag입니다"
    )

    result = registry.run(
        "suggest_tags", {"title": "RAG", "body": "RAG와 embedding"}
    )

    assert result["ok"] is True
    assert set(result["result"]["tags"]) == {"rag", "embedding"}
    assert result["result"]["source"] == "fallback"


def test_suggest_tags_llm_error_falls_back(db, monkeypatch):
    repo.create_post(title="RAG 정리", body="RAG", author="a", tags=["rag"])

    def fail(messages, **kw):
        raise RuntimeError("llm down")

    monkeypatch.setattr(handlers.llm, "chat", fail)

    result = registry.run("suggest_tags", {"title": "RAG", "body": "RAG"})

    assert result["ok"] is True
    assert result["result"]["tags"] == ["rag"]
    assert result["result"]["source"] == "fallback"


def test_suggest_tags_fallback_without_match_is_empty(db, monkeypatch):
    monkeypatch.setattr(
        handlers.llm, "chat", lambda messages, **kw: "not json"
    )

    result = registry.run("suggest_tags", {"title": "t", "body": "b"})

    assert result["ok"] is True
    assert result["result"]["tags"] == []
    assert result["result"]["source"] == "fallback"


def test_suggest_title_parses_and_dedupes(monkeypatch):
    monkeypatch.setattr(
        handlers.llm,
        "chat",
        lambda messages, **kw: (
            '{"titles": ["문맥 교환 비용 이해하기", "문맥 교환은 왜 비쌀까", '
            '"문맥 교환 비용 이해하기"]}'
        ),
    )

    result = registry.run("suggest_title", {"body": "문맥 교환 비용이 궁금합니다."})

    assert result["result"]["titles"] == [
        "문맥 교환 비용 이해하기",
        "문맥 교환은 왜 비쌀까",
    ]


def test_suggest_title_bad_output_is_error(monkeypatch):
    monkeypatch.setattr(
        handlers.llm, "chat", lambda messages, **kw: "제목은 문맥 교환입니다"
    )

    result = registry.run("suggest_title", {"body": "문맥 교환"})

    assert result["ok"] is False
    assert result["error"]["code"] == "LLM_BAD_OUTPUT"


def test_summarize_thread_summarizes_all(db, monkeypatch):
    post = repo.create_post(
        title="요약 글", body="본문 고유 내용", author="a", tags=["os"]
    )
    repo.add_comment(post_id=post["id"], author="b", body="댓글 고유 내용")
    prompts = []

    def fake_chat(messages, **kw):
        prompts.append(messages[1]["content"])
        return "요약 결과"

    monkeypatch.setattr(llm, "chat", fake_chat)

    result = registry.run(
        "summarize_thread", {"post_id": post["id"], "scope": "all"}
    )

    assert result["ok"] is True
    assert result["result"]["summary"] == "요약 결과"
    assert result["result"]["scope"] == "all"
    assert "본문 고유 내용" in prompts[0]
    assert "댓글 고유 내용" in prompts[0]


def test_summarize_thread_missing_post_returns_error(db):
    result = registry.run("summarize_thread", {"post_id": "missing"})

    assert result["ok"] is False
    assert result["error"]["code"] == "POST_NOT_FOUND"


def test_summarize_thread_rejects_bad_scope(db):
    post = repo.create_post(title="t", body="b", author="a", tags=["os"])

    result = registry.run(
        "summarize_thread", {"post_id": post["id"], "scope": "everything"}
    )

    assert result["ok"] is False
    assert result["error"]["code"] == "INVALID_ARGUMENTS"
    assert result["error"]["details"] == {"field": "scope", "reason": "enum"}


def test_call_log_records_trace_id_and_step(monkeypatch):
    monkeypatch.setitem(
        registry.TOOLS["get_post"],
        "handler",
        lambda args: {"post": {"id": args["post_id"]}},
    )

    registry.run("get_post", {"post_id": "p1"}, trace_id="run-1", step=2)

    entry = registry.call_log()[-1]
    assert entry["trace_id"] == "run-1"
    assert entry["step"] == 2
    assert registry.call_log("run-1") == [entry]


def test_call_log_redacts_text_arguments(monkeypatch):
    monkeypatch.setitem(
        registry.TOOLS["suggest_tags"],
        "handler",
        lambda args: {"tags": ["rag"]},
    )

    registry.run(
        "suggest_tags",
        {"title": "민감한 제목", "body": "민감한 본문"},
        trace_id="run-1",
        step=1,
    )

    entry = registry.call_log()[-1]
    assert entry["arguments"]["title_len"] == len("민감한 제목")
    assert entry["arguments"]["body_len"] == len("민감한 본문")
    assert "title" not in entry["arguments"]
    assert "body" not in entry["arguments"]
    assert "민감한" not in json.dumps(entry, ensure_ascii=False)


def test_call_log_redacts_result_content(monkeypatch):
    monkeypatch.setitem(
        registry.TOOLS["get_post"],
        "handler",
        lambda args: {"post": {"body": "아주 민감한 본문"}},
    )

    registry.run("get_post", {"post_id": "p1"})

    entry = registry.call_log()[-1]
    assert entry["result_keys"] == ["post"]
    assert "아주 민감한 본문" not in json.dumps(entry, ensure_ascii=False)


def test_jsonl_log_writes_redacted_entry(tmp_path, monkeypatch):
    log_path = tmp_path / "tool_calls.jsonl"
    monkeypatch.setattr(config, "LOG_PATH", str(log_path))
    monkeypatch.setattr(config, "LOG_MAX_BYTES", 10_000_000)
    monkeypatch.setattr(config, "LOG_BACKUP_COUNT", 3)
    monkeypatch.setitem(
        registry.TOOLS["suggest_tags"],
        "handler",
        lambda args: {"tags": ["rag"]},
    )

    registry.run(
        "suggest_tags",
        {"title": "민감한 제목", "body": "민감한 본문"},
        trace_id="run-1",
        step=1,
    )

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["trace_id"] == "run-1"
    assert entry["step"] == 1
    assert entry["arguments"]["title_len"] == len("민감한 제목")
    assert "민감한" not in lines[0]


def test_jsonl_log_rotates(tmp_path, monkeypatch):
    log_path = tmp_path / "tool_calls.jsonl"
    monkeypatch.setattr(config, "LOG_PATH", str(log_path))
    monkeypatch.setattr(config, "LOG_MAX_BYTES", 100)
    monkeypatch.setattr(config, "LOG_BACKUP_COUNT", 2)
    monkeypatch.setitem(
        registry.TOOLS["get_post"],
        "handler",
        lambda args: {"post": {"id": args["post_id"]}},
    )

    for index in range(5):
        registry.run(
            "get_post",
            {"post_id": f"p{index}"},
            trace_id="run-1",
            step=index,
        )

    assert log_path.exists()
    assert (tmp_path / "tool_calls.jsonl.1").exists()


def test_jsonl_log_failure_does_not_break_tool(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_PATH", str(tmp_path))
    monkeypatch.setitem(
        registry.TOOLS["get_post"],
        "handler",
        lambda args: {"post": {"id": args["post_id"]}},
    )

    result = registry.run("get_post", {"post_id": "p1"})

    assert result["ok"] is True


def test_search_posts_without_query_browses_by_days(monkeypatch):
    captured = {}

    def fake_list_posts_filtered(**kwargs):
        captured.update(kwargs)
        return [
            {
                "id": "p1",
                "title": "어제 글",
                "body": "본문 내용",
                "tags": ["rag"],
                "created_at": "2026-12-13T10:00:00+00:00",
            }
        ]

    monkeypatch.setattr(handlers.repo, "list_posts_filtered", fake_list_posts_filtered)

    result = registry.run("search_posts", {"days": 1, "limit": 3})

    assert result["ok"] is True
    assert result["result"]["mode"] == "browse"
    assert captured == {
        "tag": None,
        "days": 1,
        "include_ai_tags": False,
        "keyword": None,
        "limit": 3,
    }
    item = result["result"]["results"][0]
    assert item["post_id"] == "p1"
    assert item["score"] is None
    assert item["created_at"] == "2026-12-13T10:00:00+00:00"
    assert item["tags"] == ["rag"]
    assert item["snippet"] == "본문 내용"


def test_search_posts_without_query_requires_filter():
    result = registry.run("search_posts", {})

    assert result["ok"] is False
    assert result["error"]["code"] == "INVALID_ARGUMENTS"
    assert result["error"]["details"] == {"reason": "empty"}


def test_search_posts_result_includes_metadata(monkeypatch):
    monkeypatch.setattr(
        handlers.retriever,
        "search",
        lambda *args, **kwargs: [
            {
                "post_id": "p1",
                "title": "제목",
                "score": 0.8,
                "text": "본문",
                "source_type": "post",
                "created_at": "2026-12-13T10:00:00+00:00",
                "tags": ["rag"],
            }
        ],
    )

    result = registry.run("search_posts", {"query": "질문"})

    item = result["result"]["results"][0]
    assert item["created_at"] == "2026-12-13T10:00:00+00:00"
    assert item["tags"] == ["rag"]


def test_search_posts_drops_results_far_below_top(monkeypatch):
    monkeypatch.setattr(
        handlers.retriever,
        "search",
        lambda *args, **kwargs: [
            {
                "post_id": "p1",
                "title": "top",
                "score": 0.82,
                "source_type": "post",
                "text": "본문",
            },
            {
                "post_id": "p2",
                "title": "close",
                "score": 0.70,
                "source_type": "post",
                "text": "본문",
            },
            {
                "post_id": "p3",
                "title": "far",
                "score": 0.50,
                "source_type": "post",
                "text": "본문",
            },
        ],
    )
    monkeypatch.setattr(config, "AGENT_SEARCH_MARGIN", 0.15)

    result = registry.run("search_posts", {"query": "q", "limit": 5})

    assert [item["title"] for item in result["result"]["results"]] == [
        "top",
        "close",
    ]
    assert result["result"]["count"] == 2


def test_compose_draft_returns_only_draft_fields(monkeypatch, db):
    calls = []

    def fake_search(args):
        calls.append(("search", args))
        return {
            "mode": "search",
            "count": 2,
            "results": [
                {
                    "post_id": "p1",
                    "title": "RAG 청킹",
                    "score": 0.9,
                    "source_type": "post",
                    "snippet": "청킹 요약",
                },
                {
                    "post_id": "p2",
                    "title": "RAG 평가",
                    "score": 0.7,
                    "source_type": "post",
                    "snippet": "평가 요약",
                },
            ],
        }

    def fake_get(args):
        calls.append(("get", args))
        return {
            "post": {
                "id": "p1",
                "title": "RAG 청킹",
                "body": "참고 본문입니다.",
                "comments": [],
                "tags": ["rag"],
            }
        }

    def fake_suggest(args):
        calls.append(("tags", args))
        return {"tags": ["rag", "chunking"], "source": "llm"}

    prompts = []

    def fake_chat(messages, **kwargs):
        prompts.append(messages)
        return '{"title": "RAG 청킹 정리", "body": "초안 본문입니다."}'

    monkeypatch.setattr(handlers, "search_posts", fake_search)
    monkeypatch.setattr(handlers, "get_post", fake_get)
    monkeypatch.setattr(handlers, "suggest_tags", fake_suggest)
    monkeypatch.setattr(llm, "chat", fake_chat)
    before = repo.count_posts()

    result = registry.run(
        "compose_draft",
        {
            "topic": "RAG 청킹",
            "title": "초안 제목",
            "body": "초안 힌트",
        },
    )

    assert result["ok"] is True
    assert result["result"] == {
        "title": "RAG 청킹 정리",
        "body": "초안 본문입니다.",
        "tags": ["rag", "chunking"],
    }
    assert repo.count_posts() == before
    assert calls[0] == ("search", {"query": "RAG 청킹", "limit": 3})
    assert ("get", {"post_id": "p1"}) in calls
    assert (
        "tags",
        {"title": "RAG 청킹 정리", "body": "초안 본문입니다.", "limit": 5},
    ) in calls
    prompt = "\n".join(message["content"] for message in prompts[0])
    assert "RAG 청킹" in prompt
    assert "참고 본문입니다." in prompt
    assert "초안 힌트" in prompt


def test_compose_draft_without_related_posts_uses_topic(monkeypatch):
    monkeypatch.setattr(
        handlers,
        "search_posts",
        lambda args: {"mode": "search", "count": 0, "results": []},
    )
    monkeypatch.setattr(
        handlers,
        "get_post",
        lambda args: pytest.fail("get_post should not be called"),
    )
    monkeypatch.setattr(
        handlers,
        "suggest_tags",
        lambda args: {"tags": ["rag"], "source": "fallback"},
    )
    prompts = []

    def fake_chat(messages, **kwargs):
        prompts.append(messages)
        return '{"title": "새 초안", "body": "새 본문"}'

    monkeypatch.setattr(llm, "chat", fake_chat)

    result = registry.run("compose_draft", {"topic": "새 주제"})

    assert result["ok"] is True
    assert result["result"] == {
        "title": "새 초안",
        "body": "새 본문",
        "tags": ["rag"],
    }
    assert "새 주제" in "\n".join(message["content"] for message in prompts[0])


def test_compose_draft_rejects_bad_llm_output(monkeypatch):
    monkeypatch.setattr(
        handlers,
        "search_posts",
        lambda args: {"mode": "search", "count": 0, "results": []},
    )
    monkeypatch.setattr(llm, "chat", lambda messages, **kwargs: "not json")

    result = registry.run("compose_draft", {"topic": "주제"})

    assert result["ok"] is False
    assert result["error"]["code"] == "LLM_BAD_OUTPUT"


def test_compose_draft_schema_requires_topic():
    tools = {tool["name"]: tool for tool in registry.list_tools()}
    schema = tools["compose_draft"]["inputSchema"]

    assert schema["required"] == ["topic"]
    assert schema["properties"]["topic"]["minLength"] == 1
    assert schema["properties"]["title"]["default"] == ""
    assert schema["properties"]["body"]["default"] == ""
    assert "저장" in tools["compose_draft"]["description"]
    assert "발행하지 않는다" in tools["compose_draft"]["description"]


def test_search_posts_includes_comment_count(db, monkeypatch):
    post = add_post("댓글 있는 글", ["rag"], [1.0, 0.0])
    repo.add_comment(post["id"], "student01", "첫 번째 댓글입니다.")
    repo.add_comment(post["id"], "student02", "두 번째 댓글입니다.")
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])

    query = registry.run("search_posts", {"query": "댓글", "limit": 3})
    browse = registry.run("search_posts", {"tag": "rag", "limit": 3})
    duplicate = registry.run(
        "detect_duplicate",
        {"title": "댓글 있는 글", "body": "본문"},
    )

    assert query["result"]["results"][0]["comment_count"] == 2
    assert browse["result"]["results"][0]["comment_count"] == 2
    assert duplicate["result"]["candidates"][0]["comment_count"] == 2


def test_registry_maps_llm_chat_error_to_llm_failed(monkeypatch):
    def boom(messages, **kwargs):
        raise llm.LLMError("provider down")

    monkeypatch.setattr(llm, "chat", boom)

    result = registry.run("suggest_title", {"body": "본문"})

    assert result["ok"] is False
    assert result["error"]["code"] == "LLM_FAILED"
    assert result["error"]["message"] == "LLM 호출에 실패했습니다."
    assert registry.call_log()[-1]["error"] == "LLM_FAILED"


def test_registry_maps_llm_embed_error_to_llm_failed(monkeypatch):
    def boom(texts, **kwargs):
        raise llm.LLMError("embedding down")

    monkeypatch.setattr(llm, "embed", boom)

    result = registry.run("search_posts", {"query": "RAG"})

    assert result["ok"] is False
    assert result["error"]["code"] == "LLM_FAILED"


def test_search_posts_tag_alias_matches_post_and_comment_chunks(db, monkeypatch):
    post = add_post("임베딩 글", ["embedding"], [1.0, 0.0])
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])

    browse = registry.run("search_posts", {"tag": "임베딩", "limit": 3})
    search = registry.run(
        "search_posts",
        {"query": "임베딩", "tag": "임베딩", "limit": 3},
    )

    assert [item["post_id"] for item in browse["result"]["results"]] == [post["id"]]
    assert [item["post_id"] for item in search["result"]["results"]] == [post["id"]]


def test_detect_duplicate_boundary_at_075(monkeypatch):
    monkeypatch.setattr(config, "DUPLICATE_THRESHOLD", 0.75)
    monkeypatch.setattr(config, "SIMILAR_THRESHOLD", 0.70)
    monkeypatch.setattr(
        handlers.retriever,
        "search",
        lambda query, k: [
            {
                "post_id": "p1",
                "title": "경계 글",
                "score": 0.75,
                "source_type": "post",
                "text": "본문",
            }
        ],
    )

    result = registry.run("detect_duplicate", {"title": "새 글", "body": "내용"})

    assert result["result"]["level"] == "duplicate"
    assert result["result"]["threshold"] == 0.75
    assert result["result"]["similar_threshold"] == 0.70
