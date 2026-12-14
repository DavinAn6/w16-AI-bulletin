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
