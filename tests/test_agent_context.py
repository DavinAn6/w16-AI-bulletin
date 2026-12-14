"""Agent context budget: tool result trimming."""

import json

from agent import context


def test_trim_text_keeps_short_text():
    text, truncated = context.trim_text("짧은 글", 100)

    assert text == "짧은 글"
    assert truncated is False


def test_trim_text_cuts_at_sentence_boundary():
    text = "첫 번째 문장은 충분히 깁니다. 두 번째 문장입니다."

    trimmed, truncated = context.trim_text(text, 20)

    assert truncated is True
    assert trimmed.endswith("…")
    assert trimmed.startswith("첫 번째 문장은 충분히 깁니다.")


def test_limit_tool_result_keeps_short_result():
    result = {"post": {"title": "t", "body": "b", "comments": []}}

    limited, meta = context.limit_tool_result("get_post", result, max_chars=1000)

    assert limited == result
    assert meta["truncated"] is False


def test_limit_tool_result_trims_long_get_post_body():
    body = "문장입니다. " * 1000
    result = {
        "post": {
            "title": "t",
            "tags": ["os"],
            "body": body,
            "comments": [],
        }
    }

    limited, meta = context.limit_tool_result("get_post", result, max_chars=1000)

    assert meta["truncated"] is True
    assert meta["body_truncated"] is True
    assert meta["comments_truncated"] is False
    assert limited["post"]["title"] == "t"
    assert limited["post"]["tags"] == ["os"]
    assert len(limited["post"]["body"]) < len(body)
    assert len(json.dumps(limited, ensure_ascii=False)) <= 1000
    assert len(json.dumps(limited, ensure_ascii=False)) < len(
        json.dumps(result, ensure_ascii=False)
    )


def test_limit_tool_result_drops_comments_over_budget():
    comments = [
        {"author": "a", "body": "댓글입니다. " * 100}
        for _ in range(20)
    ]
    result = {"post": {"title": "t", "body": "본문", "comments": comments}}

    limited, meta = context.limit_tool_result("get_post", result, max_chars=800)

    assert meta["truncated"] is True
    assert meta["comments_truncated"] is True
    assert len(limited["post"]["comments"]) < len(comments)
    assert len(json.dumps(limited, ensure_ascii=False)) <= 800


def test_limit_tool_result_shrinks_other_tools():
    result = {"results": [{"snippet": "긴 내용 " * 1000}]}

    limited, meta = context.limit_tool_result("search_posts", result, max_chars=500)

    assert meta["truncated"] is True
    assert len(json.dumps(limited, ensure_ascii=False)) <= 500


def test_apply_budget_keeps_short_messages():
    messages = [
        {"role": "user", "content": "질문"},
        {"role": "tool", "tool_call_id": "t1", "content": '{"ok":true}'},
    ]

    out, meta = context.apply_budget(messages, max_chars=1000)

    assert out == messages
    assert meta["truncated"] is False
    assert meta["dropped_tool_calls"] == 0
    assert meta["chars_before"] == meta["chars_after"]


def test_apply_budget_stubs_oldest_tool_result_first():
    old = json.dumps(
        {
            "ok": True,
            "tool": "search_posts",
            "result": {
                "count": 1,
                "results": [{"post_id": "p1", "snippet": "가" * 2000}],
            },
        },
        ensure_ascii=False,
    )
    new = json.dumps(
        {
            "ok": True,
            "tool": "search_posts",
            "result": {
                "count": 1,
                "results": [{"post_id": "p2", "snippet": "나" * 2000}],
            },
        },
        ensure_ascii=False,
    )
    messages = [
        {"role": "user", "content": "질문"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "t1"}]},
        {"role": "tool", "tool_call_id": "t1", "content": old},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "t2"}]},
        {"role": "tool", "tool_call_id": "t2", "content": new},
    ]

    out, meta = context.apply_budget(messages, max_chars=3000)

    assert meta["truncated"] is True
    assert meta["dropped_tool_calls"] == 1
    stub = json.loads(out[2]["content"])
    assert stub["stub"] is True
    assert stub["tool"] == "search_posts"
    assert stub["post_ids"] == ["p1"]
    assert out[4]["content"] == new
    assert messages[2]["content"] == old


def test_apply_budget_keeps_non_tool_messages():
    messages = [
        {"role": "system", "content": "시스템 " * 200},
        {"role": "user", "content": "질문"},
        {"role": "tool", "tool_call_id": "t1", "content": "가" * 2000},
    ]

    out, meta = context.apply_budget(messages, max_chars=500)

    assert out[0] == messages[0]
    assert out[1] == messages[1]
    assert json.loads(out[2]["content"])["stub"] is True
    assert meta["over_budget"] is True


def test_tool_stub_extracts_get_post_id():
    content = json.dumps(
        {
            "ok": True,
            "tool": "get_post",
            "result": {"post": {"id": "p1", "title": "t", "body": "가" * 2000}},
        },
        ensure_ascii=False,
    )
    messages = [
        {"role": "user", "content": "질문"},
        {"role": "tool", "tool_call_id": "t1", "content": content},
    ]

    out, meta = context.apply_budget(messages, max_chars=300)

    stub = json.loads(out[1]["content"])
    assert meta["truncated"] is True
    assert stub["post_ids"] == ["p1"]
